# 🧭 Zwei BPO Copilot

> **Plataforma Corporativa de BPO Financeiro, Conciliação Automatizada e Hub ERP Bidirecional da Zwei Coorporações LTDA.**  
> Acesso online restrito por Login/Senha (**Vercel + Supabase Auth/RLS**), identidade oficial **`>Z<`**, instalável como **PWA** no computador do escritório.

---

## 🚀 Como Usar no Escritório (Passo a Passo)

1. **Login Restrito (`>Z<`):** Acesse a URL da Vercel no navegador do escritório (você também pode clicar no ícone de instalar na barra de endereços do Chrome/Edge para fixar o **Zwei BPO Copilot** na barra de tarefas do Windows) e entre com seu e-mail e senha autorizados.
2. **Carteira de Clientes:** Cadastre ou selecione a empresa (ex.: **Elite Rodas**) e configure suas contas bancárias.
3. **Conectar o ERP (Olist OAuth 2.0 ou VHSYS API):** Na aba **Mesa & Hub ERP**, clique em **⚙️ Conexão ERP & De/Para**:
   - **Olist ERP v3:** salve o `Client ID` / `Client Secret` do app Olist e clique em **Autorizar no Olist (OAuth 2.0)** (ou use os tokens já gerados);
   - **VHSYS API v2:** informe o `access-token` e `secret-access-token` (ou continue usando planilhas `.xlsx`/`.csv` caso o cliente não contrate a API);
   - **De/Para:** vincule as contas bancárias e categorias do Copilot às contas/categorias internas do ERP.
4. **Caixa de Entrada Universal:** Arraste o extrato bancário (`.ofx` / `.csv`), comprovantes (`.pdf` / `.png` / `.jpg`) e XMLs de NF-e (`.xml`) do mês. Duplicatas são barradas automaticamente por SHA-256.
5. **Revisar Categorias:** Na aba **Lançamentos & Regras**, ajuste eventuais categorias com **Memorizar regra** marcado para o Cérebro BPO aprender por empresa.
6. **Atualizar, Conferir e Enviar ao ERP:** Na aba **Mesa & Hub ERP**:
   - Clique em **`🔄 Atualizar do ERP & Conciliar`** para puxar Contas a Pagar/Receber do ERP e já bater contra o extrato bancário (com detecção de taxa de maquininha e agrupamento **N:1**);
   - Revise os itens 🟢 Conciliados, 🟡 Divergentes e 🔴 Órfãos e marque os validados como **Aprovado**;
   - Clique em **`🚀 Enviar Aprovados ao ERP`**, confira o **Modal de Prévia Obrigatória** (quantas baixas e novos lançamentos serão enviados) e confirme.
7. **Fechamento, Agenda Matinal & Relatórios:** Na aba **Radar & Fechamento**, copie o **Aviso Matinal de Vencimentos (WhatsApp)**, exporte o **PDF Executivo timbrado (`>Z<`)** e o **Excel de 5 abas**, e clique em **`🔒 Fechar Competência`** para blindar o mês entregue.

---

## 🧩 Mapa Completo de Funcionalidades — O que Fazem e Para o que Servem

| Módulo | Funcionalidade | O que faz | Para o que serve |
|---|---|---|---|
| **Segurança & Equipe** | Login Restrito + Allowlist + Auditoria | Autentica via Supabase Auth (`bcrypt`), valida e-mail na lista fechada do escritório (`owner`/`analyst`/`viewer`) e grava `audit_logs`. | Permite operar online do escritório com segurança bancária, sem risco de cadastro público ou ações sem rastro. |
| **Carteira Multi-Cliente** | Empresas, Contas & Plano de Contas | Isola dados por `workspace_id` e `client_id` (com RLS no Supabase). | Atende desde a **Elite Rodas** até dezenas de clientes de BPO sem misturar lançamentos ou regras. |
| **Caixa de Entrada** | Parsers OFX/CSV/XML/XLSX + OCR Cloud | Extrai dados de extratos, notas NF-e, planilhas e comprovantes (`pdfplumber` + `Gemini Vision` opcional) com trava SHA-256. | Elimina digitação manual e impede contabilizar arquivos ou lançamentos repetidos. |
| **Cérebro BPO** | Limpeza + Memória de Categorias | Higieniza descrições bancárias brasileiras e memoriza regras por empresa-cliente. | Faz o sistema ficar mais inteligente a cada fechamento mensal. |
| **Hub ERP Bidirecional** | Olist OAuth 2.0 + VHSYS API + De/Para | Conecta direto via API aos ERPs (com tokens criptografados em AES/Fernet), puxa títulos e envia baixas/novos lançamentos aprovados com trava `erp_sync_logs`. | Elimina o retrabalho de abrir o ERP manualmente para liquidar título por título após conciliar o banco. |
| **Mesa de Conciliação** | Semáforo + Match N:1 + Taxa Cartão | Cruza Banco × Comprovantes × ERP, agrupa 1 pagamento para N títulos, detecta descontos de maquininha e gera Lista de Pendências WhatsApp. | Encontra furos de caixa, taxas ocultas e documentos faltantes em segundos. |
| **Radar & Governança** | Agenda Matinal + PDF `>Z<` + Trava de Mês | Gera aviso diário de vencimentos para WhatsApp, relatórios PDF/Excel executivos e congela meses encerrados (`🔒 Fechar Competência`). | Profissionaliza a entrega diária e mensal ao cliente e impede alterações acidentais em meses já fechados. |
| **Cofre Fiscal Ninja** | Busca Booleana (`E`/`OU`) & Regex | Pesquisa CNPJs (com ou sem pontuação), chaves NF-e, valores e termos em todo o acervo do cliente. | Localiza qualquer nota ou comprovante instantaneamente para contabilidade ou auditoria. |

---

## ☁️ Guia de Deploy Online (Supabase + Vercel)

### 1. Configurar o Projeto Dedicado no Supabase
1. Crie um novo projeto no [Supabase](https://supabase.com) (ex.: `zwei-bpo-copilot`).
2. Abra **SQL Editor** → cole todo o conteúdo de [`supabase/migrations/001_bpo_copilot_cloud.sql`](supabase/migrations/001_bpo_copilot_cloud.sql) → clique em **Run**.
3. Em **Authentication → Providers → Email**, desative **Allow new users to sign up** (acesso restrito).
4. Em **Authentication → Users → Add user**, crie seu login principal (e-mail + senha, marcando *Auto Confirm User*).

### 2. Publicar na Vercel
Configure as seguintes variáveis de ambiente no projeto da Vercel (Settings → Environment Variables):

| Variável | Valor |
|---|---|
| `APP_MODE` | `saas` |
| `DATABASE_URL` | Connection string do Supabase **Transaction Pooler (porta 6543)** (`postgresql+psycopg://...`) |
| `SUPABASE_URL` | Project URL do Supabase (`https://xxxx.supabase.co`) |
| `SUPABASE_ANON_KEY` | Chave `anon` `public` do Supabase |
| `SUPABASE_SERVICE_ROLE_KEY` | Chave `service_role` do Supabase (usada pelo Storage privado e cadastro de equipe) |
| `SUPABASE_JWT_SECRET` | JWT Secret do Supabase (Project Settings → API) |
| `ENCRYPTION_MASTER_KEY` | Uma frase/chave longa aleatória para criptografar os tokens dos ERPs |
| `BOOTSTRAP_ADMIN_EMAIL` | Seu e-mail criado no passo 1.4 (garante que só você vire `owner` no 1º login) |
| `GEMINI_API_KEY` | *(Opcional)* Chave da API Gemini para leitura de fotos de comprovantes na nuvem |

Depois publique pela Vercel (conectando o GitHub ou rodando `npx vercel --prod` na raiz do projeto). Quando quiser trocar o domínio `*.vercel.app` para `bpo.zweicoorp.com.br`, basta adicionar o domínio no painel da Vercel e atualizar `PUBLIC_APP_URL`.

---

## 🧪 Desenvolvimento & Testes Locais

```powershell
# Rodar suíte completa de testes (Backend + Auth SaaS + Hub ERP)
.\.venv\Scripts\pytest.exe -v

# Validar tipagem e build de produção do Frontend
cd web
npm run typecheck
npm run build
```
