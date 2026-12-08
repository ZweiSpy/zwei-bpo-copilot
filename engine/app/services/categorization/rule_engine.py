"""Motor de categorização BPO: Plano de Contas padrão + Heurísticas BR + Memória por Cliente."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import BankTransaction, Category, CategoryRule
from app.services.categorization.cleaner import normalize_merchant_pattern


DEFAULT_BPO_CATEGORIES: list[tuple[str, str, str, str]] = [
    # (name, type, dre_group, color)
    ("Vendas de Produtos", "income", "Receita Bruta", "#4ADE80"),
    ("Prestação de Serviços", "income", "Receita Bruta", "#22C55E"),
    ("Recebimentos Cartão / Maquininha", "income", "Receita Bruta", "#10B981"),
    ("Outras Receitas", "income", "Outras Receitas", "#2DD4BF"),
    ("Fornecedores / Mercadorias", "expense", "Custos Diretos (CMV)", "#F97316"),
    ("Fretes e Logística", "expense", "Custos Diretos (CMV)", "#FB923C"),
    ("Impostos e Tributos (DAS / DARF / ISS)", "expense", "Impostos sobre Vendas", "#EF4444"),
    ("Aluguel e Condomínio", "expense", "Despesas Operacionais", "#A855F7"),
    ("Energia, Água e Internet", "expense", "Despesas Operacionais", "#38BDF8"),
    ("Folha, Pró-Labore e Encargos", "expense", "Despesas com Pessoal", "#EC4899"),
    ("Marketing e Tráfego Pago", "expense", "Despesas Comerciais", "#F59E0B"),
    ("Software, ERP e Assinaturas", "expense", "Despesas Administrativas", "#22D3EE"),
    ("Contabilidade e BPO Financeiro", "expense", "Despesas Administrativas", "#6366F1"),
    ("Manutenção, Peças e Combustível", "expense", "Despesas Operacionais", "#EAB308"),
    ("Tarifas Bancárias e Taxas", "expense", "Despesas Financeiras", "#F43F5E"),
    ("Juros, Multas e IOF", "expense", "Despesas Financeiras", "#DC2626"),
    ("Outras Despesas", "expense", "Despesas Operacionais", "#94A3B8"),
]


@dataclass(frozen=True)
class HeuristicBucket:
    category_name: str
    direction: str  # credit | debit
    keywords: tuple[str, ...]


HEURISTIC_BUCKETS: tuple[HeuristicBucket, ...] = (
    HeuristicBucket(
        "Recebimentos Cartão / Maquininha",
        "credit",
        ("STONE", "CIELO", "REDE", "GETNET", "PAGSEGURO", "PAGBANK", "SUMUP", "INFINITEPAY", "MERCADO PAGO", "TON"),
    ),
    HeuristicBucket(
        "Vendas de Produtos",
        "credit",
        ("VENDA", "SCOOTER", "MOTO", "CLIENTE", "PEDIDO", "PIX"),
    ),
    HeuristicBucket(
        "Energia, Água e Internet",
        "debit",
        ("LIGHT", "ENEL", "CPFL", "CEMIG", "COPEL", "CEDAE", "AGUAS DO RIO", "SABESP", "VIVO", "CLARO", "TIM", "OI FIBRA", "STARLINK"),
    ),
    HeuristicBucket(
        "Impostos e Tributos (DAS / DARF / ISS)",
        "debit",
        ("DAS", "SIMPLES NACIONAL", "DARF", "PGDAS", "FGTS", "INSS", "GPS", "ISS", "ICMS", "SEFAZ", "RECEITA FEDERAL", "PREFEITURA"),
    ),
    HeuristicBucket(
        "Tarifas Bancárias e Taxas",
        "debit",
        ("TARIFA", "ANUIDADE", "CESTA", "MANUTENCAO CONTA", "TAXA BOLETO", "TAXA PIX", "PACOTE SERV"),
    ),
    HeuristicBucket(
        "Juros, Multas e IOF",
        "debit",
        ("IOF", "JUROS", "MULTA", "ENCARGOS", "MORA"),
    ),
    HeuristicBucket(
        "Software, ERP e Assinaturas",
        "debit",
        ("OLIST", "TINY", "VHSYS", "CONTA AZUL", "GOOGLE CLOUD", "GOOGLE WORKSPACE", "AWS", "VERCEL", "SUPABASE", "OPENAI", "MICROSOFT", "ADOBE", "CANVA"),
    ),
    HeuristicBucket(
        "Marketing e Tráfego Pago",
        "debit",
        ("META ADS", "FACEBOOK", "FACEBK", "INSTAGRAM", "GOOGLE ADS", "TIKTOK", "TRAFEGO"),
    ),
    HeuristicBucket(
        "Fretes e Logística",
        "debit",
        ("CORREIOS", "JADLOG", "LOGGI", "LALAMOVE", "AZUL CARGO", "BRASPRESS", "TRANSPORTADORA", "FRETE"),
    ),
    HeuristicBucket(
        "Manutenção, Peças e Combustível",
        "debit",
        ("POSTO", "IPIRANGA", "SHELL", "PETROBRAS", "AUTO PECAS", "OFICINA", "BORRACHARIA", "UBER", "99POP", "SEM PARAR"),
    ),
    HeuristicBucket(
        "Aluguel e Condomínio",
        "debit",
        ("ALUGUEL", "IMOBILIARIA", "CONDOMINIO", "LOCACAO"),
    ),
    HeuristicBucket(
        "Contabilidade e BPO Financeiro",
        "debit",
        ("CONTABIL", "CONTABILIDADE", "ZWEI", "BPO", "HONORARIOS"),
    ),
    HeuristicBucket(
        "Folha, Pró-Labore e Encargos",
        "debit",
        ("SALARIO", "FOLHA", "PRO LABORE", "PROLABORE", "FERIAS", "DECIMO TERCEIRO", "ADIANTAMENTO"),
    ),
    HeuristicBucket(
        "Fornecedores / Mercadorias",
        "debit",
        ("DISTRIBUIDORA", "ATACADO", "FORNECEDOR", "IMPORTADORA", "BATERIA", "ELETRICA", "FABRICA"),
    ),
)


def seed_default_categories(db: Session, workspace_id: str, client_id: str) -> list[Category]:
    """Cria o plano de contas BPO padrão para um novo cliente caso ainda não possua categorias."""
    existing = db.scalars(
        select(Category).where(Category.workspace_id == workspace_id, Category.client_id == client_id)
    ).all()
    if existing:
        return list(existing)

    created: list[Category] = []
    for name, ctype, dre_group, color in DEFAULT_BPO_CATEGORIES:
        cat = Category(
            workspace_id=workspace_id,
            client_id=client_id,
            name=name,
            type=ctype,
            dre_group=dre_group,
            color=color,
        )
        db.add(cat)
        created.append(cat)
    db.flush()
    return created


def suggest_category(
    db: Session,
    workspace_id: str,
    client_id: str,
    raw_description: str,
    direction: str,
) -> tuple[str | None, str]:
    """Retorna (category_id, confidence) usando regras aprendidas do cliente + heurística BR."""
    pattern = normalize_merchant_pattern(raw_description)
    if not pattern:
        return None, "unclassified"

    # 1) Regra exata memorizada para o cliente
    rules = db.scalars(
        select(CategoryRule).where(
            CategoryRule.workspace_id == workspace_id,
            CategoryRule.client_id == client_id,
            CategoryRule.direction == direction,
        )
    ).all()

    for rule in rules:
        if rule.merchant_pattern == pattern:
            rule.hit_count += 1
            return rule.category_id, "exact_rule"

    # 2) Match parcial por inclusão em regra aprendida do cliente
    for rule in sorted(rules, key=lambda r: len(r.merchant_pattern), reverse=True):
        if len(rule.merchant_pattern) >= 4 and (
            rule.merchant_pattern in pattern or pattern in rule.merchant_pattern
        ):
            rule.hit_count += 1
            return rule.category_id, "learned"

    # 3) Heurística brasileira mapeada ao plano de contas do cliente
    upper_raw = f"{pattern} {raw_description.upper()}"
    categories = db.scalars(
        select(Category).where(
            Category.workspace_id == workspace_id,
            Category.client_id == client_id,
        )
    ).all()
    cat_by_name = {c.name.lower(): c for c in categories}

    for bucket in HEURISTIC_BUCKETS:
        if bucket.direction != direction:
            continue
        if any(kw in upper_raw for kw in bucket.keywords):
            cat = cat_by_name.get(bucket.category_name.lower())
            if cat:
                return cat.id, "heuristic"

    return None, "unclassified"


def learn_category_rule(
    db: Session,
    workspace_id: str,
    client_id: str,
    merchant_pattern: str,
    direction: str,
    category_id: str,
    apply_retroactive: bool = True,
    competence_month: str | None = None,
) -> tuple[CategoryRule, int]:
    """Memoriza regra para o cliente e aplica retroativamente nos lançamentos equivalentes."""
    pattern = merchant_pattern.strip().upper()
    if not pattern:
        raise ValueError("Padrão de estabelecimento vazio para memorizar regra.")

    existing = db.scalar(
        select(CategoryRule).where(
            CategoryRule.workspace_id == workspace_id,
            CategoryRule.client_id == client_id,
            CategoryRule.merchant_pattern == pattern,
            CategoryRule.direction == direction,
        )
    )
    if existing:
        existing.category_id = category_id
        existing.source = "learned"
        existing.hit_count += 1
        rule = existing
    else:
        rule = CategoryRule(
            workspace_id=workspace_id,
            client_id=client_id,
            merchant_pattern=pattern,
            direction=direction,
            category_id=category_id,
            source="learned",
            hit_count=1,
        )
        db.add(rule)
    db.flush()

    updated_count = 0
    if apply_retroactive:
        stmt = select(BankTransaction).where(
            BankTransaction.workspace_id == workspace_id,
            BankTransaction.client_id == client_id,
            BankTransaction.merchant_pattern == pattern,
            BankTransaction.direction == direction,
        )
        if competence_month:
            stmt = stmt.where(BankTransaction.competence_month == competence_month)
        txs = db.scalars(stmt).all()
        for tx in txs:
            if tx.category_confidence != "manual" or tx.category_id != category_id:
                tx.category_id = category_id
                tx.category_confidence = "exact_rule"
                updated_count += 1

    return rule, updated_count
