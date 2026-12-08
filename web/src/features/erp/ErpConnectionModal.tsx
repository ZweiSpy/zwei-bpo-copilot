import React, { useEffect, useState } from 'react';
import { X, Link2, Key, ArrowLeftRight, RefreshCw } from 'lucide-react';
import {
  api,
  type BankAccount,
  type Category,
  type Client,
  type ErpConnectionStatus,
  type ErpMapping,
} from '../../shared/api';

interface Props {
  client: Client;
  redirectUri: string;
  onClose: () => void;
  onToast: (msg: string) => void;
}

export const ErpConnectionModal: React.FC<Props> = ({ client, redirectUri, onClose, onToast }) => {
  const [tab, setTab] = useState<'olist' | 'vhsys' | 'mapping'>('olist');
  const [statuses, setStatuses] = useState<ErpConnectionStatus[]>([]);
  const [localAccounts, setLocalAccounts] = useState<BankAccount[]>(client.bank_accounts);
  const [localCategories, setLocalCategories] = useState<Category[]>([]);
  const [mappings, setMappings] = useState<ErpMapping[]>([]);
  const [remoteAccounts, setRemoteAccounts] = useState<Array<{ id: string; name: string }>>([]);
  const [remoteCategories, setRemoteCategories] = useState<Array<{ id: string; name: string }>>([]);

  // Olist fields
  const [olistClientId, setOlistClientId] = useState('');
  const [olistClientSecret, setOlistClientSecret] = useState('');
  const [olistAccessToken, setOlistAccessToken] = useState('');
  const [olistRefreshToken, setOlistRefreshToken] = useState('');
  const [defaultAccId, setDefaultAccId] = useState('');

  // VHSYS fields
  const [vhsysAccess, setVhsysAccess] = useState('');
  const [vhsysSecret, setVhsysSecret] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setLocalAccounts(client.bank_accounts);
    loadData();
  }, [client.id]);

  async function loadData() {
    try {
      const [st, cats, maps] = await Promise.all([
        api.listErpConnections(client.id),
        api.listCategories(client.id),
        api.listErpMappings(client.id),
      ]);
      setStatuses(st);
      setLocalCategories(cats);
      setMappings(maps);
      const olistSt = st.find((s) => s.provider === 'olist');
      if (olistSt?.default_erp_account_id) setDefaultAccId(olistSt.default_erp_account_id);
    } catch {
      // ignore
    }
  }

  async function handleSaveOlist(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const st = await api.saveErpConnection(client.id, {
        provider: 'olist',
        client_id_oauth: olistClientId,
        client_secret_oauth: olistClientSecret,
        access_token: olistAccessToken,
        refresh_token: olistRefreshToken,
        default_erp_account_id: defaultAccId,
      });
      setStatuses(st);
      onToast('Credenciais Olist criptografadas e salvas para esta empresa!');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao salvar Olist.');
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveVhsys(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const st = await api.saveErpConnection(client.id, {
        provider: 'vhsys',
        vhsys_access_token: vhsysAccess,
        vhsys_secret_token: vhsysSecret,
        default_erp_account_id: defaultAccId,
      });
      setStatuses(st);
      onToast('Chaves VHSYS API criptografadas e salvas!');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao salvar VHSYS.');
    } finally {
      setBusy(false);
    }
  }

  async function handleLoadRemoteCatalog() {
    setBusy(true);
    try {
      const cat = await api.fetchErpCatalog(client.id, 'auto');
      setRemoteAccounts(cat.accounts);
      setRemoteCategories(cat.categories);
      onToast(`Catálogo remoto carregado (${cat.provider.toUpperCase()}): ${cat.accounts.length} contas e ${cat.categories.length} categorias.`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao consultar catálogo do ERP.');
    } finally {
      setBusy(false);
    }
  }

  async function handleMappingChange(
    mappingType: 'bank_account' | 'category',
    localId: string,
    remoteId: string,
    remoteName: string,
  ) {
    const provider = client.erp_type === 'vhsys' ? 'vhsys' : 'olist';
    try {
      await api.saveErpMapping(client.id, {
        erp_provider: provider,
        mapping_type: mappingType,
        local_id: localId,
        remote_id: remoteId,
        remote_name: remoteName,
      });
      const updated = await api.listErpMappings(client.id);
      setMappings(updated);
      onToast('Mapeamento De/Para salvo!');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao salvar De/Para.');
    }
  }

  const olistStatus = statuses.find((s) => s.provider === 'olist');
  const vhsysStatus = statuses.find((s) => s.provider === 'vhsys');

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="zwei-card max-h-[90vh] w-full max-w-3xl overflow-y-auto p-6">
        <div className="flex items-center justify-between border-b border-zwei-border pb-4">
          <div>
            <h2 className="text-lg font-bold text-zwei-primary">
              Hub de Conectores ERP & De/Para — {client.name}
            </h2>
            <p className="text-xs text-zwei-muted">
              Credenciais criptografadas individualmente por empresa (AES/Fernet).
            </p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 hover:bg-zwei-surfaceAlt">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Abas */}
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            onClick={() => setTab('olist')}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold ${
              tab === 'olist' ? 'bg-cyan-400/20 text-zwei-primary ring-1 ring-cyan-400/40' : 'bg-zwei-surfaceAlt text-zwei-muted'
            }`}
          >
            Olist ERP (API v3 OAuth 2.0)
          </button>
          <button
            onClick={() => setTab('vhsys')}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold ${
              tab === 'vhsys' ? 'bg-cyan-400/20 text-zwei-primary ring-1 ring-cyan-400/40' : 'bg-zwei-surfaceAlt text-zwei-muted'
            }`}
          >
            VHSYS API v2 (Módulo API)
          </button>
          <button
            onClick={() => setTab('mapping')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold ${
              tab === 'mapping' ? 'bg-cyan-400/20 text-zwei-primary ring-1 ring-cyan-400/40' : 'bg-zwei-surfaceAlt text-zwei-muted'
            }`}
          >
            <ArrowLeftRight className="h-3.5 w-3.5" /> De/Para Contas & Categorias
          </button>
        </div>

        {tab === 'olist' && (
          <form onSubmit={handleSaveOlist} className="mt-5 space-y-4">
            <div className="rounded-lg border border-zwei-border bg-zwei-surfaceAlt p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  Status Olist:{' '}
                  <strong className={olistStatus?.configured ? 'text-emerald-400' : 'text-amber-300'}>
                    {olistStatus?.configured ? 'Conectado e Pronto' : 'Aguardando Conexão OAuth 2.0'}
                  </strong>
                </span>
                {olistStatus?.oauth_authorize_url && (
                  <a
                    href={olistStatus.oauth_authorize_url}
                    className="zwei-btn-primary inline-flex items-center gap-1.5 text-xs"
                  >
                    <Link2 className="h-3.5 w-3.5" /> Autorizar no Olist (OAuth 2.0)
                  </a>
                )}
              </div>
              <div className="mt-2 text-[11px] text-zwei-muted">
                Redirect URI oficial para cadastrar no aplicativo Olist:{' '}
                <code className="text-zwei-primary">{redirectUri}</code>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs text-zwei-muted">Olist Client ID (App OAuth)</label>
                <input
                  className="zwei-input mt-1 w-full"
                  placeholder="Salve para habilitar o botão OAuth 2.0 acima"
                  value={olistClientId}
                  onChange={(e) => setOlistClientId(e.target.value)}
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">Olist Client Secret</label>
                <input
                  type="password"
                  className="zwei-input mt-1 w-full"
                  placeholder="••••••••••••"
                  value={olistClientSecret}
                  onChange={(e) => setOlistClientSecret(e.target.value)}
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">Access Token (opcional se usar botão OAuth)</label>
                <input
                  type="password"
                  className="zwei-input mt-1 w-full"
                  value={olistAccessToken}
                  onChange={(e) => setOlistAccessToken(e.target.value)}
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">Refresh Token (opcional se usar botão OAuth)</label>
                <input
                  type="password"
                  className="zwei-input mt-1 w-full"
                  value={olistRefreshToken}
                  onChange={(e) => setOlistRefreshToken(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="text-xs text-zwei-muted">ID da Conta Financeira Padrão no Olist (para baixas)</label>
              <input
                className="zwei-input mt-1 w-full"
                placeholder="Ex.: 123456"
                value={defaultAccId}
                onChange={(e) => setDefaultAccId(e.target.value)}
              />
            </div>

            <button type="submit" disabled={busy} className="zwei-btn-primary">
              Salvar Configuração Olist
            </button>
          </form>
        )}

        {tab === 'vhsys' && (
          <form onSubmit={handleSaveVhsys} className="mt-5 space-y-4">
            <div className="rounded-lg border border-zwei-border bg-zwei-surfaceAlt p-3.5 text-xs">
              Status VHSYS API:{' '}
              <strong className={vhsysStatus?.configured ? 'text-emerald-400' : 'text-amber-300'}>
                {vhsysStatus?.configured ? 'Chaves Ativas' : 'Não configurado (usando modo Planilha CSV/XLSX)'}
              </strong>
              <p className="mt-1 text-zwei-muted">
                Se o cliente possui o módulo de API do VHSYS contratado, informe o par de tokens abaixo para habilitar o pull e envio direto.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs text-zwei-muted">VHSYS access-token</label>
                <input
                  type="password"
                  className="zwei-input mt-1 w-full"
                  value={vhsysAccess}
                  onChange={(e) => setVhsysAccess(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">VHSYS secret-access-token</label>
                <input
                  type="password"
                  className="zwei-input mt-1 w-full"
                  value={vhsysSecret}
                  onChange={(e) => setVhsysSecret(e.target.value)}
                  required
                />
              </div>
            </div>

            <button type="submit" disabled={busy} className="zwei-btn-primary inline-flex items-center gap-1.5">
              <Key className="h-4 w-4" /> Salvar Chaves VHSYS
            </button>
          </form>
        )}

        {tab === 'mapping' && (
          <div className="mt-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zwei-border bg-zwei-surfaceAlt p-3 text-xs">
              <span>Vincule suas contas e categorias locais aos IDs internos do ERP para baixas e novos lançamentos.</span>
              <button
                type="button"
                onClick={handleLoadRemoteCatalog}
                disabled={busy}
                className="zwei-btn-secondary inline-flex items-center gap-1.5 text-xs"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} /> Buscar Lista do ERP
              </button>
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase text-zwei-muted">Contas Bancárias</h3>
              {localAccounts.map((acc) => {
                const cur = mappings.find((m) => m.mapping_type === 'bank_account' && m.local_id === acc.id);
                return (
                  <div key={acc.id} className="grid grid-cols-1 items-center gap-2 sm:grid-cols-2">
                    <span className="text-xs font-medium">{acc.bank_name}</span>
                    {remoteAccounts.length > 0 ? (
                      <select
                        className="zwei-input text-xs"
                        value={cur?.remote_id ?? ''}
                        onChange={(e) => {
                          const found = remoteAccounts.find((r) => r.id === e.target.value);
                          handleMappingChange('bank_account', acc.id, e.target.value, found?.name ?? '');
                        }}
                      >
                        <option value="">— Selecione conta no ERP —</option>
                        {remoteAccounts.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.name} (ID: {r.id})
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        className="zwei-input text-xs"
                        placeholder="ID da conta no ERP"
                        defaultValue={cur?.remote_id ?? ''}
                        onBlur={(e) => {
                          if (e.target.value.trim()) {
                            handleMappingChange('bank_account', acc.id, e.target.value.trim(), '');
                          }
                        }}
                      />
                    )}
                  </div>
                );
              })}
            </div>

            <div className="space-y-2 pt-2">
              <h3 className="text-xs font-semibold uppercase text-zwei-muted">Principais Categorias</h3>
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {localCategories.map((cat) => {
                  const cur = mappings.find((m) => m.mapping_type === 'category' && m.local_id === cat.id);
                  return (
                    <div key={cat.id} className="grid grid-cols-1 items-center gap-2 sm:grid-cols-2">
                      <span className="text-xs">{cat.name}</span>
                      {remoteCategories.length > 0 ? (
                        <select
                          className="zwei-input text-xs"
                          value={cur?.remote_id ?? ''}
                          onChange={(e) => {
                            const found = remoteCategories.find((r) => r.id === e.target.value);
                            handleMappingChange('category', cat.id, e.target.value, found?.name ?? '');
                          }}
                        >
                          <option value="">— Selecione categoria no ERP —</option>
                          {remoteCategories.map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.name} (ID: {r.id})
                            </option>
                          ))}
                        </select>
                      ) : (
                        <input
                          className="zwei-input text-xs"
                          placeholder="ID da categoria no ERP"
                          defaultValue={cur?.remote_id ?? ''}
                          onBlur={(e) => {
                            if (e.target.value.trim()) {
                              handleMappingChange('category', cat.id, e.target.value.trim(), '');
                            }
                          }}
                        />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
