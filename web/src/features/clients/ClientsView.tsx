import React, { useState } from 'react';
import { Building2, Plus, Sparkles, Landmark, Trash2, CheckCircle2 } from 'lucide-react';
import { api, type Client } from '../../shared/api';
import { formatBRL } from '../../shared/format';

interface Props {
  clients: Client[];
  selectedClientId: string;
  competenceMonth: string;
  onSelectClient: (id: string) => void;
  onRefresh: () => Promise<void>;
  onToast: (msg: string) => void;
}

export const ClientsView: React.FC<Props> = ({
  clients,
  selectedClientId,
  competenceMonth,
  onSelectClient,
  onRefresh,
  onToast,
}) => {
  const [name, setName] = useState('');
  const [cnpj, setCnpj] = useState('');
  const [erpType, setErpType] = useState<'olist' | 'vhsys' | 'vhsys_sheet' | 'none'>('olist');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);

  const [accClientId, setAccClientId] = useState<string | null>(null);
  const [bankName, setBankName] = useState('');
  const [agency, setAgency] = useState('');
  const [accountNumber, setAccountNumber] = useState('');
  const [initialBalance, setInitialBalance] = useState('0');

  async function handleCreateClient(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setLoading(true);
    try {
      const created = await api.createClient({ name, cnpj, erp_type: erpType, notes });
      setName('');
      setCnpj('');
      setNotes('');
      await onRefresh();
      onSelectClient(created.id);
      onToast(`Empresa "${created.name}" cadastrada com plano de contas BPO padrão!`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao criar empresa.');
    } finally {
      setLoading(false);
    }
  }

  async function handleSeedDemo() {
    setLoading(true);
    try {
      const res = await api.seedEliteRodasDemo(competenceMonth);
      await onRefresh();
      if (typeof res.client_id === 'string') onSelectClient(res.client_id);
      onToast(
        `Piloto Elite Rodas (${competenceMonth}) carregado: ${res.files_imported} arquivos, ${res.transactions_created} lançamentos e conciliação pronta!`,
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao gerar piloto.');
    } finally {
      setLoading(false);
    }
  }

  async function handleAddAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!accClientId || !bankName.trim()) return;
    setLoading(true);
    try {
      await api.createBankAccount(accClientId, {
        bank_name: bankName,
        agency,
        account_number: accountNumber,
        initial_balance: Number(initialBalance.replace(',', '.')) || 0,
      });
      setBankName('');
      setAgency('');
      setAccountNumber('');
      setInitialBalance('0');
      setAccClientId(null);
      await onRefresh();
      onToast('Conta bancária adicionada com sucesso!');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao adicionar conta.');
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteClient(client: Client) {
    if (!window.confirm(`Remover "${client.name}" e todos os seus dados locais?`)) return;
    try {
      await api.deleteClient(client.id);
      await onRefresh();
      onToast(`Empresa "${client.name}" removida.`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao remover empresa.');
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Carteira Multi-Cliente</h1>
          <p className="text-sm text-zwei-muted">
            Cada empresa opera com contas, plano de contas, regras de categoria e cofre isolados por{' '}
            <code className="text-zwei-primary">client_id</code>.
          </p>
        </div>
        <button
          onClick={handleSeedDemo}
          disabled={loading}
          className="zwei-btn-primary inline-flex items-center gap-2"
        >
          <Sparkles className="h-4 w-4" />
          Carregar Piloto Elite Rodas ({competenceMonth})
        </button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Formulário de Nova Empresa */}
        <form onSubmit={handleCreateClient} className="zwei-card space-y-4 p-5">
          <div className="flex items-center gap-2 font-semibold text-zwei-primary">
            <Plus className="h-4 w-4" /> Nova Empresa-Cliente
          </div>
          <div className="space-y-1">
            <label className="text-xs text-zwei-muted">Nome da Empresa *</label>
            <input
              className="zwei-input w-full"
              placeholder="Ex.: Elite Rodas LTDA"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs text-zwei-muted">CNPJ</label>
            <input
              className="zwei-input w-full"
              placeholder="00.000.000/0001-00"
              value={cnpj}
              onChange={(e) => setCnpj(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs text-zwei-muted">ERP Principal</label>
            <select
              className="zwei-input w-full"
              value={erpType}
              onChange={(e) => setErpType(e.target.value as 'olist' | 'vhsys' | 'vhsys_sheet' | 'none')}
            >
              <option value="olist">Olist ERP (API v3 OAuth 2.0)</option>
              <option value="vhsys">VHSYS (API v2 Direta)</option>
              <option value="vhsys_sheet">VHSYS (Planilha CSV/XLSX)</option>
              <option value="none">Sem ERP (Apenas Banco + Comprovantes)</option>
            </select>
          </div>
          <div className="space-y-1">
            <label className="text-xs text-zwei-muted">Observações Operacionais</label>
            <textarea
              className="zwei-input w-full"
              rows={2}
              placeholder="Dia de fechamento, contato do financeiro..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>
          <button type="submit" disabled={loading} className="zwei-btn-primary w-full">
            Cadastrar Empresa
          </button>
        </form>

        {/* Lista da Carteira */}
        <div className="space-y-4 lg:col-span-2">
          {clients.length === 0 ? (
            <div className="zwei-card flex flex-col items-center justify-center p-10 text-center">
              <Building2 className="mb-3 h-10 w-10 text-zwei-primary opacity-70" />
              <p className="font-medium">Nenhuma empresa cadastrada ainda</p>
              <p className="mt-1 text-sm text-zwei-muted">
                Cadastre sua primeira empresa ao lado ou clique em{' '}
                <strong>Carregar Piloto Elite Rodas</strong> para testar todo o fluxo em segundos.
              </p>
            </div>
          ) : (
            clients.map((cl) => {
              const active = cl.id === selectedClientId;
              return (
                <div
                  key={cl.id}
                  className={`zwei-card p-5 transition ${active ? 'ring-2 ring-zwei-primary' : ''}`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-lg font-semibold">{cl.name}</h3>
                        {active && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-cyan-500/15 px-2.5 py-0.5 text-xs font-medium text-zwei-primary">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Ativa
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-zwei-muted">
                        CNPJ: {cl.cnpj || 'Não informado'} • ERP:{' '}
                        <span className="font-medium uppercase text-zwei-text">{cl.erp_type}</span>
                      </p>
                      {cl.notes && <p className="mt-1 text-xs text-zwei-muted">{cl.notes}</p>}
                    </div>
                    <div className="flex items-center gap-2">
                      {!active && (
                        <button
                          onClick={() => onSelectClient(cl.id)}
                          className="zwei-btn-primary text-xs"
                        >
                          Selecionar
                        </button>
                      )}
                      <button
                        onClick={() => setAccClientId(accClientId === cl.id ? null : cl.id)}
                        className="zwei-btn-secondary inline-flex items-center gap-1 text-xs"
                      >
                        <Landmark className="h-3.5 w-3.5" /> + Conta
                      </button>
                      <button
                        onClick={() => handleDeleteClient(cl)}
                        className="rounded-lg border border-rose-500/30 p-2 text-rose-400 hover:bg-rose-500/10"
                        title="Remover empresa"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Contas Bancárias */}
                  <div className="mt-4 flex flex-wrap gap-2">
                    {cl.bank_accounts.length === 0 ? (
                      <span className="text-xs text-zwei-muted">
                        Nenhuma conta cadastrada (será criada automaticamente ao importar OFX/CSV).
                      </span>
                    ) : (
                      cl.bank_accounts.map((acc) => (
                        <div
                          key={acc.id}
                          className="rounded-lg border border-zwei-border bg-zwei-surfaceAlt px-3 py-1.5 text-xs"
                        >
                          <span className="font-semibold">{acc.bank_name}</span>
                          {acc.account_number && (
                            <span className="text-zwei-muted">
                              {' '}
                              • Ag {acc.agency || '—'} / Cc {acc.account_number}
                            </span>
                          )}
                          <span className="ml-2 text-zwei-primary">
                            Inicial: {formatBRL(acc.initial_balance)}
                          </span>
                        </div>
                      ))
                    )}
                  </div>

                  {/* Formulário inline nova conta */}
                  {accClientId === cl.id && (
                    <form
                      onSubmit={handleAddAccount}
                      className="mt-4 grid grid-cols-1 gap-2 rounded-lg border border-zwei-border bg-zwei-bg/50 p-3 sm:grid-cols-5"
                    >
                      <input
                        className="zwei-input sm:col-span-2"
                        placeholder="Banco (ex: Inter PJ)"
                        value={bankName}
                        onChange={(e) => setBankName(e.target.value)}
                        required
                      />
                      <input
                        className="zwei-input"
                        placeholder="Agência"
                        value={agency}
                        onChange={(e) => setAgency(e.target.value)}
                      />
                      <input
                        className="zwei-input"
                        placeholder="Conta"
                        value={accountNumber}
                        onChange={(e) => setAccountNumber(e.target.value)}
                      />
                      <div className="flex gap-2">
                        <input
                          className="zwei-input w-full"
                          placeholder="Saldo inicial"
                          value={initialBalance}
                          onChange={(e) => setInitialBalance(e.target.value)}
                        />
                        <button type="submit" className="zwei-btn-primary px-3">
                          Salvar
                        </button>
                      </div>
                    </form>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
