-- =============================================================================
-- Zwei BPO Copilot — Migration 001: Schema Cloud Completo + RLS + Storage
-- Execute no SQL Editor do projeto dedicado no Supabase.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Workspaces (Escritório BPO)
CREATE TABLE IF NOT EXISTS public.workspaces (
  id VARCHAR(64) PRIMARY KEY,
  name VARCHAR(160) NOT NULL,
  plan_tier VARCHAR(32) NOT NULL DEFAULT 'saas_office',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Allowlist de Operadores do Escritório (Acesso Fechado por Login)
CREATE TABLE IF NOT EXISTS public.workspace_members (
  id VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
  workspace_id VARCHAR(64) NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  user_id VARCHAR(64),
  email VARCHAR(180) NOT NULL,
  full_name VARCHAR(160) NOT NULL DEFAULT '',
  role VARCHAR(24) NOT NULL DEFAULT 'analyst', -- owner | analyst | viewer
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_ws_member_email UNIQUE (workspace_id, email)
);
CREATE INDEX IF NOT EXISTS ix_ws_members_email ON public.workspace_members (lower(email));
CREATE INDEX IF NOT EXISTS ix_ws_members_uid ON public.workspace_members (user_id);

-- 3. Empresas-Clientes da Carteira
CREATE TABLE IF NOT EXISTS public.clients (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  name VARCHAR(180) NOT NULL,
  cnpj VARCHAR(32) NOT NULL DEFAULT '',
  erp_type VARCHAR(32) NOT NULL DEFAULT 'olist',
  status VARCHAR(24) NOT NULL DEFAULT 'active',
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_clients_workspace ON public.clients (workspace_id);

-- 4. Conexões ERP Criptografadas por Empresa (Olist OAuth2 / VHSYS API)
CREATE TABLE IF NOT EXISTS public.client_erp_connections (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  provider VARCHAR(32) NOT NULL, -- olist | vhsys
  auth_mode VARCHAR(32) NOT NULL DEFAULT 'oauth2',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  encrypted_credentials TEXT NOT NULL DEFAULT '',
  token_expires_at TIMESTAMPTZ,
  default_erp_account_id VARCHAR(120) NOT NULL DEFAULT '',
  default_erp_account_name VARCHAR(160) NOT NULL DEFAULT '',
  last_sync_at TIMESTAMPTZ,
  status_message TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_client_erp_provider UNIQUE (client_id, provider)
);

-- 5. Mapeamento De/Para (Contas e Categorias Copilot <-> ERP)
CREATE TABLE IF NOT EXISTS public.erp_account_mappings (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  erp_provider VARCHAR(32) NOT NULL,
  mapping_type VARCHAR(32) NOT NULL, -- bank_account | category
  local_id VARCHAR(64) NOT NULL,
  remote_id VARCHAR(120) NOT NULL,
  remote_name VARCHAR(180) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_erp_mapping_local UNIQUE (client_id, erp_provider, mapping_type, local_id)
);

-- 6. Contas Bancárias & Plano de Contas & Regras Memorizadas
CREATE TABLE IF NOT EXISTS public.bank_accounts (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  bank_name VARCHAR(120) NOT NULL,
  agency VARCHAR(32) NOT NULL DEFAULT '',
  account_number VARCHAR(64) NOT NULL DEFAULT '',
  initial_balance DOUBLE PRECISION NOT NULL DEFAULT 0.0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_bank_accounts_ws_client ON public.bank_accounts (workspace_id, client_id);

CREATE TABLE IF NOT EXISTS public.categories (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  name VARCHAR(120) NOT NULL,
  type VARCHAR(16) NOT NULL,
  dre_group VARCHAR(64) NOT NULL DEFAULT 'Despesas Operacionais',
  color VARCHAR(24) NOT NULL DEFAULT '#22D3EE',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_category_client_name_type UNIQUE (client_id, name, type)
);
CREATE INDEX IF NOT EXISTS ix_categories_ws_client ON public.categories (workspace_id, client_id);

CREATE TABLE IF NOT EXISTS public.category_rules (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  merchant_pattern VARCHAR(180) NOT NULL,
  direction VARCHAR(16) NOT NULL DEFAULT 'debit',
  category_id VARCHAR(64) NOT NULL REFERENCES public.categories(id) ON DELETE CASCADE,
  source VARCHAR(24) NOT NULL DEFAULT 'learned',
  hit_count INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_rule_client_pattern_dir UNIQUE (client_id, merchant_pattern, direction)
);
CREATE INDEX IF NOT EXISTS ix_category_rules_ws_client ON public.category_rules (workspace_id, client_id);

-- 7. Documentos, Transações Bancárias & Títulos ERP
CREATE TABLE IF NOT EXISTS public.documents (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  competence_month VARCHAR(7) NOT NULL,
  doc_type VARCHAR(32) NOT NULL,
  filename VARCHAR(255) NOT NULL,
  mime_type VARCHAR(120) NOT NULL DEFAULT 'application/octet-stream',
  size_bytes INTEGER NOT NULL DEFAULT 0,
  sha256_hash VARCHAR(64) NOT NULL,
  storage_key VARCHAR(512) NOT NULL,
  extracted_text TEXT NOT NULL DEFAULT '',
  extracted_json TEXT NOT NULL DEFAULT '{}',
  parsed_amount DOUBLE PRECISION,
  parsed_date VARCHAR(10),
  parsed_counterparty VARCHAR(200) NOT NULL DEFAULT '',
  parsed_cpf_cnpj VARCHAR(32) NOT NULL DEFAULT '',
  ocr_used BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_documents_client_sha256 UNIQUE (client_id, sha256_hash)
);
CREATE INDEX IF NOT EXISTS ix_documents_ws_client_month ON public.documents (workspace_id, client_id, competence_month);

CREATE TABLE IF NOT EXISTS public.bank_transactions (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  bank_account_id VARCHAR(64) NOT NULL REFERENCES public.bank_accounts(id) ON DELETE CASCADE,
  competence_month VARCHAR(7) NOT NULL,
  date VARCHAR(10) NOT NULL,
  amount DOUBLE PRECISION NOT NULL,
  direction VARCHAR(16) NOT NULL,
  raw_description TEXT NOT NULL,
  clean_description VARCHAR(255) NOT NULL,
  merchant_pattern VARCHAR(180) NOT NULL DEFAULT '',
  category_id VARCHAR(64) REFERENCES public.categories(id) ON DELETE SET NULL,
  category_confidence VARCHAR(24) NOT NULL DEFAULT 'unclassified',
  fitid VARCHAR(120) NOT NULL DEFAULT '',
  fingerprint_hash VARCHAR(64) NOT NULL,
  source_document_id VARCHAR(64) REFERENCES public.documents(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_tx_account_fingerprint UNIQUE (bank_account_id, fingerprint_hash)
);
CREATE INDEX IF NOT EXISTS ix_bank_tx_ws_client_month ON public.bank_transactions (workspace_id, client_id, competence_month);

CREATE TABLE IF NOT EXISTS public.erp_entries (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  competence_month VARCHAR(7) NOT NULL,
  source VARCHAR(32) NOT NULL DEFAULT 'olist_api',
  external_id VARCHAR(120) NOT NULL DEFAULT '',
  entry_type VARCHAR(16) NOT NULL,
  due_date VARCHAR(10) NOT NULL,
  payment_date VARCHAR(10),
  amount DOUBLE PRECISION NOT NULL,
  counterparty VARCHAR(200) NOT NULL DEFAULT '',
  cpf_cnpj VARCHAR(32) NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  status VARCHAR(24) NOT NULL DEFAULT 'open',
  document_number VARCHAR(80) NOT NULL DEFAULT '',
  fingerprint_hash VARCHAR(64) NOT NULL,
  raw_json TEXT NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_erp_client_source_fp UNIQUE (client_id, source, fingerprint_hash)
);
CREATE INDEX IF NOT EXISTS ix_erp_entries_ws_client_month ON public.erp_entries (workspace_id, client_id, competence_month);

-- 8. Conciliação, Logs de Push ERP, Fechamento de Mês e Auditoria
CREATE TABLE IF NOT EXISTS public.reconciliation_matches (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  competence_month VARCHAR(7) NOT NULL,
  bank_transaction_id VARCHAR(64) REFERENCES public.bank_transactions(id) ON DELETE CASCADE,
  document_id VARCHAR(64) REFERENCES public.documents(id) ON DELETE SET NULL,
  erp_entry_id VARCHAR(64) REFERENCES public.erp_entries(id) ON DELETE SET NULL,
  group_key VARCHAR(64) NOT NULL DEFAULT '',
  status VARCHAR(24) NOT NULL,
  match_type VARCHAR(32) NOT NULL DEFAULT 'auto_exact',
  confidence DOUBLE PRECISION NOT NULL DEFAULT 1.0,
  diff_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
  approved BOOLEAN NOT NULL DEFAULT FALSE,
  synced_to_erp BOOLEAN NOT NULL DEFAULT FALSE,
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_recon_ws_client_month ON public.reconciliation_matches (workspace_id, client_id, competence_month);

CREATE TABLE IF NOT EXISTS public.erp_sync_logs (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  competence_month VARCHAR(7) NOT NULL,
  provider VARCHAR(32) NOT NULL,
  action VARCHAR(32) NOT NULL, -- settle_entry | create_entry
  reconciliation_match_id VARCHAR(64) NOT NULL,
  remote_entry_id VARCHAR(120) NOT NULL DEFAULT '',
  status VARCHAR(24) NOT NULL, -- success | error | dry_run
  payload_summary TEXT NOT NULL DEFAULT '{}',
  response_summary TEXT NOT NULL DEFAULT '{}',
  actor_email VARCHAR(180) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_erp_sync_logs_match ON public.erp_sync_logs (reconciliation_match_id, status);

CREATE TABLE IF NOT EXISTS public.closed_months (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64) NOT NULL REFERENCES public.clients(id) ON DELETE CASCADE,
  competence_month VARCHAR(7) NOT NULL,
  is_locked BOOLEAN NOT NULL DEFAULT TRUE,
  closed_by_email VARCHAR(180) NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_closed_client_month UNIQUE (client_id, competence_month)
);

CREATE TABLE IF NOT EXISTS public.audit_logs (
  id VARCHAR(64) PRIMARY KEY,
  workspace_id VARCHAR(64) NOT NULL,
  client_id VARCHAR(64),
  actor_email VARCHAR(180) NOT NULL DEFAULT '',
  action VARCHAR(64) NOT NULL,
  target_type VARCHAR(64) NOT NULL DEFAULT '',
  target_id VARCHAR(64) NOT NULL DEFAULT '',
  details_json TEXT NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_audit_logs_ws_created ON public.audit_logs (workspace_id, created_at DESC);

-- =============================================================================
-- 9. Row Level Security (RLS) Estrita por Workspace Autorizado
-- =============================================================================
CREATE OR REPLACE FUNCTION public.user_has_workspace_access(target_ws VARCHAR)
RETURNS BOOLEAN
LANGUAGE sql
SECURITY DEFINER
STABLE
SET search_path = public
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.workspace_members wm
    WHERE wm.workspace_id = target_ws
      AND wm.is_active = TRUE
      AND (
        wm.user_id = auth.uid()::text
        OR lower(wm.email) = lower(coalesce(auth.jwt() ->> 'email', ''))
      )
  );
$$;

DO $$
DECLARE
  t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'workspaces', 'workspace_members', 'clients', 'client_erp_connections',
    'erp_account_mappings', 'bank_accounts', 'categories', 'category_rules',
    'documents', 'bank_transactions', 'erp_entries', 'reconciliation_matches',
    'erp_sync_logs', 'closed_months', 'audit_logs'
  ]
  LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', t);
    EXECUTE format('DROP POLICY IF EXISTS "ws_isolation_%s" ON public.%I;', t, t);
    IF t = 'workspaces' THEN
      EXECUTE format(
        'CREATE POLICY "ws_isolation_%s" ON public.%I FOR ALL USING (public.user_has_workspace_access(id)) WITH CHECK (public.user_has_workspace_access(id));',
        t, t
      );
    ELSE
      EXECUTE format(
        'CREATE POLICY "ws_isolation_%s" ON public.%I FOR ALL USING (public.user_has_workspace_access(workspace_id)) WITH CHECK (public.user_has_workspace_access(workspace_id));',
        t, t
      );
    END IF;
  END LOOP;
END $$;

-- 10. Bucket Privado no Supabase Storage para Documentos BPO
INSERT INTO storage.buckets (id, name, public)
VALUES ('bpo-documents', 'bpo-documents', FALSE)
ON CONFLICT (id) DO NOTHING;
