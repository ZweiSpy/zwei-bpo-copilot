"""Orquestrador da Caixa de Entrada Universal (Ingestão em lote + SHA-256 + Parsers + OCR)."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import StorageAdapter, compute_sha256
from app.models.entities import BankAccount, BankTransaction, Document, ErpEntry
from app.models.schemas import IngestBatchResponse, IngestFileResult
from app.services.categorization.cleaner import clean_statement_description, normalize_merchant_pattern
from app.services.categorization.rule_engine import suggest_category
from app.services.ocr.receipt_ocr import extract_receipt_data
from app.services.parsers.csv_parser import parse_csv_statement
from app.services.parsers.ofx_parser import parse_ofx
from app.services.parsers.spreadsheet_parser import parse_erp_spreadsheet
from app.services.parsers.xml_nfe_parser import parse_xml_nfe


def detect_doc_type(filename: str, hint: str | None = None) -> str:
    if hint and hint in ("statement", "receipt", "nfe", "erp_sheet", "other"):
        return hint
    lower = filename.lower()
    if lower.endswith(".ofx"):
        return "statement"
    if lower.endswith(".xml"):
        return "nfe"
    if lower.endswith((".xlsx", ".xlsm")):
        return "erp_sheet"
    if lower.endswith(".csv"):
        if any(k in lower for k in ("vhsys", "olist", "pagar", "receber", "erp", "contas")):
            return "erp_sheet"
        return "statement"
    if lower.endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp")):
        return "receipt"
    return "other"


def _resolve_default_account(db: Session, workspace_id: str, client_id: str, bank_account_id: str | None) -> BankAccount:
    if bank_account_id:
        acc = db.scalar(
            select(BankAccount).where(
                BankAccount.id == bank_account_id,
                BankAccount.workspace_id == workspace_id,
                BankAccount.client_id == client_id,
            )
        )
        if acc:
            return acc
    acc = db.scalar(
        select(BankAccount).where(
            BankAccount.workspace_id == workspace_id,
            BankAccount.client_id == client_id,
        )
    )
    if acc:
        return acc
    # Cria conta principal automaticamente se cliente ainda não cadastrou
    acc = BankAccount(
        workspace_id=workspace_id,
        client_id=client_id,
        bank_name="Conta Principal",
        agency="",
        account_number="",
        initial_balance=0.0,
    )
    db.add(acc)
    db.flush()
    return acc


def ingest_files_batch(
    db: Session,
    storage: StorageAdapter,
    workspace_id: str,
    client_id: str,
    competence_month: str,
    files: list[tuple[str, str, bytes]],  # (filename, mime_type, content)
    bank_account_id: str | None = None,
    doc_type_hint: str | None = None,
) -> IngestBatchResponse:
    """Processa um lote heterogêneo de arquivos com desduplicação SHA-256."""
    results: list[IngestFileResult] = []
    imported_count = 0
    duplicate_count = 0
    error_count = 0
    total_tx_created = 0
    total_erp_created = 0

    for filename, mime_type, content in files:
        if not content:
            error_count += 1
            results.append(
                IngestFileResult(filename=filename, status="error", message="Arquivo vazio.")
            )
            continue

        sha = compute_sha256(content)
        existing_doc = db.scalar(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.client_id == client_id,
                Document.sha256_hash == sha,
            )
        )
        if existing_doc:
            duplicate_count += 1
            results.append(
                IngestFileResult(
                    filename=filename,
                    status="duplicate",
                    doc_type=existing_doc.doc_type,
                    document_id=existing_doc.id,
                    message="Arquivo já importado anteriormente (bloqueado por SHA-256).",
                )
            )
            continue

        doc_type = detect_doc_type(filename, doc_type_hint)
        try:
            storage_key, sha = storage.save(workspace_id, client_id, filename, content)
            extracted_text = ""
            extracted_json: dict = {}
            parsed_amount: float | None = None
            parsed_date: str | None = None
            parsed_counterparty = ""
            parsed_cpf_cnpj = ""
            ocr_used = False
            tx_created = 0
            tx_dups = 0
            erp_created = 0

            doc = Document(
                workspace_id=workspace_id,
                client_id=client_id,
                competence_month=competence_month,
                doc_type=doc_type,
                filename=Path(filename).name,
                mime_type=mime_type or "application/octet-stream",
                size_bytes=len(content),
                sha256_hash=sha,
                storage_key=storage_key,
            )
            db.add(doc)
            db.flush()

            if doc_type == "statement":
                account = _resolve_default_account(db, workspace_id, client_id, bank_account_id)
                parsed_txs, extracted_text = (
                    parse_ofx(content, account.id)
                    if filename.lower().endswith(".ofx")
                    else parse_csv_statement(content, account.id)
                )
                extracted_json = {"transactions_found": len(parsed_txs), "bank_account_id": account.id}

                for ptx in parsed_txs:
                    dup_tx = db.scalar(
                        select(BankTransaction).where(
                            BankTransaction.bank_account_id == account.id,
                            BankTransaction.fingerprint_hash == ptx.fingerprint_hash,
                        )
                    )
                    if dup_tx:
                        tx_dups += 1
                        continue
                    clean_desc = clean_statement_description(ptx.raw_description)
                    pattern = normalize_merchant_pattern(ptx.raw_description)
                    cat_id, conf = suggest_category(db, workspace_id, client_id, ptx.raw_description, ptx.direction)
                    tx_month = ptx.date[:7] if len(ptx.date) >= 7 and ptx.date != "1970-01-01" else competence_month
                    tx = BankTransaction(
                        workspace_id=workspace_id,
                        client_id=client_id,
                        bank_account_id=account.id,
                        competence_month=tx_month,
                        date=ptx.date,
                        amount=ptx.amount,
                        direction=ptx.direction,
                        raw_description=ptx.raw_description,
                        clean_description=clean_desc,
                        merchant_pattern=pattern,
                        category_id=cat_id,
                        category_confidence=conf,
                        fitid=ptx.fitid,
                        fingerprint_hash=ptx.fingerprint_hash,
                        source_document_id=doc.id,
                    )
                    db.add(tx)
                    tx_created += 1

            elif doc_type == "nfe":
                nfe = parse_xml_nfe(content)
                extracted_text = nfe.extracted_text
                parsed_amount = nfe.valor_total
                parsed_date = nfe.data_emissao
                parsed_counterparty = nfe.emitente_nome or nfe.destinatario_nome
                parsed_cpf_cnpj = nfe.emitente_cnpj or nfe.destinatario_cpf_cnpj
                extracted_json = {
                    "chave_acesso": nfe.chave_acesso,
                    "numero": nfe.numero,
                    "emitente": nfe.emitente_nome,
                    "emitente_cnpj": nfe.emitente_cnpj,
                    "destinatario": nfe.destinatario_nome,
                    "destinatario_cpf_cnpj": nfe.destinatario_cpf_cnpj,
                    "itens": nfe.itens[:15],
                }

            elif doc_type == "receipt":
                rec = extract_receipt_data(content, filename)
                extracted_text = rec.extracted_text
                ocr_used = rec.ocr_used
                parsed_amount = rec.amount
                parsed_date = rec.date
                parsed_counterparty = rec.counterparty
                parsed_cpf_cnpj = rec.cpf_cnpj
                extracted_json = {
                    "bank": rec.bank,
                    "payment_type": rec.payment_type,
                    "ocr_used": rec.ocr_used,
                }

            elif doc_type == "erp_sheet":
                source_tag = "vhsys_sheet" if "vhsys" in filename.lower() else "spreadsheet"
                erp_rows, extracted_text = parse_erp_spreadsheet(content, filename, source=source_tag)
                extracted_json = {"erp_rows_found": len(erp_rows), "source": source_tag}
                for er in erp_rows:
                    dup_erp = db.scalar(
                        select(ErpEntry).where(
                            ErpEntry.client_id == client_id,
                            ErpEntry.source == source_tag,
                            ErpEntry.fingerprint_hash == er.fingerprint_hash,
                        )
                    )
                    if dup_erp:
                        continue
                    entry_month = er.due_date[:7] if len(er.due_date) >= 7 else competence_month
                    db.add(
                        ErpEntry(
                            workspace_id=workspace_id,
                            client_id=client_id,
                            competence_month=entry_month,
                            source=source_tag,
                            external_id=er.external_id,
                            entry_type=er.entry_type,
                            due_date=er.due_date,
                            payment_date=er.payment_date,
                            amount=er.amount,
                            counterparty=er.counterparty,
                            cpf_cnpj=er.cpf_cnpj,
                            description=er.description,
                            status=er.status,
                            document_number=er.document_number,
                            fingerprint_hash=er.fingerprint_hash,
                            raw_json=json.dumps({"filename": filename}),
                        )
                    )
                    erp_created += 1
            else:
                extracted_text = content.decode("utf-8", errors="ignore")[:50000]

            doc.extracted_text = extracted_text
            doc.extracted_json = json.dumps(extracted_json, ensure_ascii=False)
            doc.parsed_amount = parsed_amount
            doc.parsed_date = parsed_date
            doc.parsed_counterparty = parsed_counterparty
            doc.parsed_cpf_cnpj = parsed_cpf_cnpj
            doc.ocr_used = ocr_used

            db.commit()
            imported_count += 1
            total_tx_created += tx_created
            total_erp_created += erp_created

            results.append(
                IngestFileResult(
                    filename=filename,
                    status="imported",
                    doc_type=doc_type,
                    document_id=doc.id,
                    transactions_created=tx_created,
                    transactions_duplicated=tx_dups,
                    erp_entries_created=erp_created,
                    ocr_used=ocr_used,
                    message="Importado com sucesso.",
                )
            )
        except Exception as exc:
            db.rollback()
            error_count += 1
            results.append(
                IngestFileResult(
                    filename=filename,
                    status="error",
                    doc_type=doc_type,
                    message=f"Erro ao processar: {exc}",
                )
            )

    return IngestBatchResponse(
        client_id=client_id,
        competence_month=competence_month,
        total_files=len(files),
        imported_count=imported_count,
        duplicate_count=duplicate_count,
        error_count=error_count,
        transactions_created=total_tx_created,
        erp_entries_created=total_erp_created,
        results=results,
    )
