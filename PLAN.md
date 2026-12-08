# 🗺️ PLAN.md — Planejamento & Escopo (Zwei BPO Copilot v2.0 Online)

> **Fonte da verdade operacional** do **Zwei BPO Copilot**.  
> **Governança:** Ver [`AGENTS.md`](AGENTS.md) | **Especificação Técnica:** Ver [`SDD.md`](SDD.md)

- **Projeto:** `Projeto_Zwei_BPO_Copilot`
- **Tech Lead & Auditor:** Vinícius Tavares de Miranda (Zwei)
- **Co-PO, Arquiteto, Dev Principal & QA:** Antigravity
- **Identidade Visual:** Logo oficial **`>Z<` Neon** (mesma do `Zwei Finance`) em Login, Sidebar, Favicon, PWA e Relatórios PDF.
- **Arquitetura:** Full-Stack Online Restrita (**Vercel + Supabase Auth/PostgreSQL RLS/Storage**) mantendo modo Desktop Local compatível para testes offline.

---

## 📊 1. Painel Geral de Fases

| Fase | Nome | Foco | Status | Auditoria Tech Lead |
|---|---|---|---|---|
| **Fase 0** | Fundação, Desenho & Governança | Pasta + `README.md`, `PLAN.md`, `SDD.md`, `AGENTS.md` | 🟢 Concluída | ✅ Aprovada (23/11/2026) |
| **Fase 1** | Base Multi-Cliente & Identidade Zwei | UI React/Tailwind (`>Z<` logo + PWA) + API FastAPI + Modelo Multi-Tenant | 🟢 Concluída | ✅ Validada |
| **Fase 2** | Caixa de Entrada Universal & OCR Híbrido | Upload em lote, SHA-256, OFX/CSV/XML/XLSX + OCR Local/Gemini Vision | 🟢 Concluída | ✅ Validada |
| **Fase 3** | Cérebro de Categorização | Limpeza de extratos BR, heurística e memória de regras por cliente | 🟢 Concluída | ✅ Validada |
| **Fase 4** | Hub ERP Bidirecional (Olist + VHSYS) | OAuth 2.0 Olist, chaves VHSYS API, Pull+Conciliação 1-clique, De/Para e Push Seguro | 🟢 Concluída | ⏳ Pronto p/ teste no Escritório |
| **Fase 5** | Radar, Agenda Matinal, Relatórios & Cofre | Agenda WhatsApp, Match N:1, Trava de Mês, PDF `>Z<`, Excel 5 abas e Cofre Ninja | 🟢 Concluída | ⏳ Pronto p/ teste no Escritório |
| **Fase 6** | Online Restrito (Vercel + Supabase) | Login fechado Supabase Auth (`workspace_members`), RLS SQL, Storage privado e `vercel.json` | 🟢 Publicada | ✅ Online em `zwei-bpo-copilot.vercel.app` |
| **Fase 7 (v2.0.1 + v2.1)** | Hotfix Serverless + Onda 1 Produtividade | Bundle `engine/**`, Lazy DB + sanitização URL, Login Fail-Closed, Pacotes `.ZIP`, Upload Direto `> 4.5 MB` e Modo Turbo (`≥ 95%` + Teclado) | 🟢 Concluída | ⏳ Pronto p/ validação ao vivo |

---

## ✅ 2. Escopo Implementado (v2.0 Online + Hub ERP)

1. **Acesso Online Restrito (Escritório):**
   - Tela de Login corporativa com logo `>Z<` (sem cadastro público);
   - Senhas gerenciadas exclusivamente pelo **Supabase Auth (`bcrypt`)**;
   - Allowlist `workspace_members` (`owner`, `analyst`, `viewer`) + tela **Equipe & Auditoria** onde o Owner cria o login/senha de novos operadores direto no Supabase Auth.
2. **Hub de Conectores ERP Bidirecional:**
   - **Olist ERP (API v3 OAuth 2.0):** fluxo completo de autorização HTTPS (`/api/v1/erp/olist/callback`), renovação automática de tokens e criptografia AES/Fernet por empresa;
   - **VHSYS (API v2):** par `access-token` / `secret-access-token` por empresa + fallback via planilha CSV/XLSX;
   - **Botão 1 (`🔄 Atualizar do ERP & Conciliar`):** puxa títulos e concilia contra OFX/CSV/XLSX em 1 clique;
   - **Botão 2 (`🚀 Enviar Aprovados ao ERP`):** modal de **Prévia Obrigatória (Dry-Run Visual)** para dar baixa em títulos existentes e lançar despesas/receitas avulsas aprovadas, blindado por `erp_sync_logs` (zero duplicidade).
3. **6 Evoluções Operacionais do Co-PO:**
   - **Agenda Matinal de Vencimentos (WhatsApp 1-clique)** no Radar de Caixa;
   - **Conciliação Agrupada N:1** (automática e manual) + **Detecção de Taxa de Maquininha**;
   - **Trava de Fechamento de Competência (`🔒 Fechar Mês`)** bloqueando alterações acidentais (`HTTP 409`);
   - **Trilha de Auditoria (`audit_logs`)** registrando todas as ações do escritório;
   - **OCR Cloud Híbrido** (`pdfplumber` + `Gemini Flash Vision` opcional na Vercel);
   - **PWA Instalável no Escritório + Relatórios PDF com Logo `>Z<`**.

---

## 🚀 3. Checklist Final de Publicação Online (Supabase + Vercel)

- [ ] **Passo 1 (Supabase):** Criar projeto dedicado `zwei-bpo-copilot` no Supabase e rodar [`supabase/migrations/001_bpo_copilot_cloud.sql`](supabase/migrations/001_bpo_copilot_cloud.sql) no SQL Editor.
- [ ] **Passo 2 (Primeiro Login):** Em `Authentication → Providers → Email`, desmarcar *Allow new users to sign up* e criar seu usuário principal em `Authentication → Users → Add user`.
- [ ] **Passo 3 (Vercel):** Subir o repositório na Vercel configurando as variáveis de ambiente (`APP_MODE=saas`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `ENCRYPTION_MASTER_KEY`, `BOOTSTRAP_ADMIN_EMAIL`).
- [ ] **Passo 4 (Piloto no Escritório):** Acessar o domínio `*.vercel.app` no escritório, logar, conectar o OAuth 2.0 do Olist na **Elite Rodas** e validar a conciliação + prévia de envio.
- [ ] **Passo 5 (Futuro):** Apontar subdomínio próprio (ex.: `bpo.zweicoorp.com.br`) e registrar o projeto em `CATALOGO_PROJETOS_KEY.md`.
