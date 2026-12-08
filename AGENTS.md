# 🤖 AGENTS.md — Governança & Divisão de Papéis (Zwei BPO Copilot)

> Define **quem faz o quê**, como as decisões são tomadas e quais portões de qualidade precisam ser cumpridos antes de avançar de fase no **Zwei BPO Copilot**.

---

## 1. Papéis & Responsabilidades

Neste projeto adotamos o modelo **Tech Lead Auditor + Agente Full-Cycle (Co-PO + Engenharia)**, para que você possa focar em **auditar, validar e aprovar** sem precisar redigir especificações de produto do zero.

| Papel | Responsável | O que faz | O que NÃO precisa fazer |
|---|---|---|---|
| **Tech Lead & Auditor** | **Vinícius (Zwei)** | • Aprova o desenho de cada fase antes do código;<br>• Audita arquitetura, segurança, isolamento de dados e aderência ao negócio real (piloto **Elite Rodas**);<br>• Valida trade-offs técnicos (ex.: transição Desktop → SaaS, credenciais Olist);<br>• Dá o **"Aprovado"** formal em [`PLAN.md`](PLAN.md) para liberar a próxima fase. | • Não precisa escrever histórias de produto ou specs do zero;<br>• Não precisa investigar detalhes de implementação sem um resumo claro e objetivo preparado pelo agente. |
| **Co-PO (Propositor de Produto)** | **Antigravity** | • Traduz dores reais de BPO Financeiro em fluxos de tela, regras de negócio e entregas incrementais;<br>• Explica de forma clara e visual **como o sistema vai ficar** antes de construir;<br>• Apresenta opções com recomendação fundamentada quando houver decisão de produto em aberto;<br>• Mantém [`README.md`](README.md) e [`PLAN.md`](PLAN.md) sempre atualizados. | • **Não** aprova sozinho mudanças de escopo macro, custos externos ou escrita real em ERPs de produção sem o aval do Tech Lead. |
| **Arquiteto & Dev Principal** | **Antigravity** | • Implementa Frontend (`web/`), Backend (`engine/`), Wrapper Desktop (`desktop/`) e Migrations (`supabase/`);<br>• Garante a arquitetura *Local-First, Cloud-Ready* descrita em [`SDD.md`](SDD.md);<br>• Mantém código modular, tipado e sem acoplamento indevido. | • Não mistura lógica de negócio em rotas ou componentes visuais;<br>• Não pula o padrão de adaptadores (`DatabaseAdapter`, `StorageAdapter`, `AuthAdapter`). |
| **QA & Auditor Técnico Interno** | **Antigravity** | • Escreve e executa testes automatizados (`pytest`, typecheck, build) antes de entregar qualquer fase;<br>• Verifica ausência de segredos expostos, duplicidade de dados e quebras de isolamento por `client_id`;<br>• Prepara um **Relatório de Auditoria curto** (o que foi feito, como testar, resultados dos testes e riscos) para revisão rápida do Tech Lead. | • Nunca reporta uma tarefa como concluída sem rodar os testes e comprovar a execução. |

---

## 2. Fluxo Operacional de Cada Fase

```text
1. PROPOSTA (Antigravity / Co-PO)
   └─ Apresenta plano objetivo da fase: telas, fluxos, arquivos e critérios de aceite.
        │
        ▼
2. GATE DE APROVAÇÃO (Tech Lead / Vinícius)
   └─ Revisa o desenho, pede ajustes se necessário e autoriza execução.
        │
        ▼
3. IMPLEMENTAÇÃO + TESTES (Antigravity / Dev + QA)
   └─ Codifica seguindo SDD.md, roda testes automatizados e valida localmente.
        │
        ▼
4. RELATÓRIO DE AUDITORIA (Antigravity → Tech Lead)
   └─ Entrega resumo direto: mudanças feitas, evidências de testes e roteiro curto de validação manual.
        │
        ▼
5. ACEITE & AVANÇO (Tech Lead / Vinícius)
   └─ Audita, testa o que achar crítico e aprova o fechamento da fase no PLAN.md.
```

---

## 3. Regras Obrigatórias para Agentes

### 3.1 Disciplina de Documentação
- **Antes de começar qualquer tarefa**, ler [`SDD.md`](SDD.md) e o status atual em [`PLAN.md`](PLAN.md).
- Sempre que uma decisão técnica relevante for tomada com o Tech Lead, registrá-la na tabela **Registro de Decisões** do [`PLAN.md`](PLAN.md).
- Se uma nova funcionalidade impactar o usuário final, atualizar também o [`README.md`](README.md).

### 3.2 Arquitetura & Transição Desktop → Web SaaS
- **Nunca** acoplar regras de domínio ao `PyWebView` ou a sintaxe exclusiva de SQLite que impeça migração para PostgreSQL/Supabase.
- Toda query de dados financeiros ou documentos deve filtrar explicitamente por `workspace_id` e `client_id`.
- Manter separação estrita: `web/` (UI), `engine/` (API + regras + OCR + parsers), `desktop/` (apenas inicializador da janela nativa).

### 3.3 Segurança, Segredos & Dados Reais (Elite Rodas)
- **Proibido** commitar `.env`, tokens OAuth do Olist, bancos `.db` com dados reais, extratos bancários reais, PDFs de clientes ou arquivos `.pfx`.
- O `.gitignore` deve bloquear desde a Fase 1: `.env`, `*.db`, `*.sqlite*`, `data/`, `storage/`, `*.pfx`, `*.ofx`, `*.pdf` (exceto fixtures sintéticas anonimizadas em `tests/fixtures/`).
- Testes automatizados devem usar **exclusivamente dados fictícios/anonimizados**.
- Integração com **Olist ERP** deve suportar `OLIST_DRY_RUN=true` e operar em modo **somente leitura** na v1.0.

### 3.4 Definition of Done (DoD) — Checklist Antes de Pedir Auditoria ao Tech Lead
Antes de marcar um item/fase como pronto para auditoria, o agente deve garantir:
- [ ] Código segue estritamente [`SDD.md`](SDD.md) e o escopo aprovado em [`PLAN.md`](PLAN.md).
- [ ] Testes automatizados do backend (`pytest`) executados e **100% verdes**.
- [ ] Typecheck e build do frontend (`tsc --noEmit` / `npm run build`) executados sem erros.
- [ ] Nenhum segredo ou arquivo real de cliente no `git status` / pasta versionada.
- [ ] [`PLAN.md`](PLAN.md) atualizado com status e evidências.
- [ ] Resumo executivo preparado em linguagem clara para auditoria rápida do Tech Lead.

---

## 4. Fontes de Verdade por Assunto

| Assunto | Documento |
|---|---|
| Como usar e o que cada funcionalidade faz | [`README.md`](README.md) |
| Escopo, fases, progresso e decisões aprovadas | [`PLAN.md`](PLAN.md) |
| Arquitetura, pastas, banco e guardrails técnicos | [`SDD.md`](SDD.md) |
| Papéis, fluxo de trabalho e checklist de auditoria | [`AGENTS.md`](AGENTS.md) |
