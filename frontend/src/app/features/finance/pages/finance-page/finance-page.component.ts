import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import {
  AccountMovementItem,
  AccountMovementsData,
  AiSuggestionItem,
  BalanceSheetData,
  CashFlowProjectionData,
  DirectCashFlowData,
  IncomeStatementData,
  MonthlyDreItem,
  ProjectionScenario,
  ReconciliationData,
  TaxRegime,
  WeekTitleDetailItem,
  WeekTitlesData,
  WorkingCapitalData,
} from '../../models/finance.model';
import { FinanceService } from '../../services/finance.service';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';
import { FINANCE_HELP } from '../../utils/finance-help-copy';

export type FinanceViewTab = 'cash-flow' | 'dre' | 'balance-sheet' | 'reconciliation';

@Component({
  selector: 'app-finance-page',
  standalone: true,
  imports: [CommonModule, FormsModule, InfoHelpComponent],
  templateUrl: './finance-page.component.html',
  styleUrl: './finance-page.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FinancePageComponent implements OnInit {
  private readonly financeService = inject(FinanceService);

  readonly help = FINANCE_HELP;
  readonly activeTab = signal<FinanceViewTab>('cash-flow');
  readonly scenario = signal<ProjectionScenario>('nominal');
  readonly regime = signal<TaxRegime>('presumido');

  readonly loading = signal<boolean>(false);
  readonly errorMessage = signal<string | null>(null);

  readonly cashFlow = signal<DirectCashFlowData | null>(null);
  readonly projection = signal<CashFlowProjectionData | null>(null);
  readonly dre = signal<IncomeStatementData | null>(null);
  readonly balanceSheet = signal<BalanceSheetData | null>(null);
  readonly workingCapital = signal<WorkingCapitalData | null>(null);
  readonly reconciliation = signal<ReconciliationData | null>(null);

  // Estados de detalhamento expansível (Extrato linha a linha)
  readonly expandedCashMonth = signal<string | null>(null);
  readonly monthMovementsCache = signal<Record<string, AccountMovementsData>>({});
  readonly monthMovementsLoading = signal<boolean>(false);
  readonly monthSearchTerm = signal<string>('');
  readonly monthTypeFilter = signal<'ALL' | 'ENTRADA' | 'SAIDA'>('ALL');

  readonly expandedProjectionWeek = signal<string | null>(null);
  readonly weekTitlesCache = signal<Record<string, WeekTitlesData>>({});
  readonly weekTitlesLoading = signal<boolean>(false);
  readonly weekSearchTerm = signal<string>('');
  readonly weekTypeFilter = signal<'ALL' | 'ENTRADA' | 'SAIDA'>('ALL');
  readonly showOpexBreakdown = signal<boolean>(false);

  // Estados da classificação assistida por IA (gemini-4-hydrogen)
  readonly aiLoading = signal<boolean>(false);
  readonly aiError = signal<string | null>(null);
  readonly aiModel = signal<string | null>(null);
  readonly aiSuggestions = signal<AiSuggestionItem[]>([]);
  readonly approvalFeedback = signal<string | null>(null);

  readonly dfcOptions = ['FCO', 'FCI', 'FCF', 'NAO_CLASSIFICADO'];
  readonly dreOptions = [
    'recebimentos',
    'cmv_compras',
    'comerciais',
    'logisticas',
    'administrativas',
    'pessoal',
    'resultado_financeiro',
    'impostos',
    'impostos_lucro',
    'nao_classificadas',
  ];
  readonly bpOptions = [
    'caixa',
    'contas_a_receber',
    'estoques',
    'tributos_a_recuperar',
    'fornecedores',
    'obrigacoes_fiscais',
    'passivo_circulante_outros',
    'nao_classificado',
  ];

  readonly currentYearMonth = computed(() => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  });

  /** Último mês fechado na DRE (evita distorção do mês corrente parcial nos KPIs). */
  readonly referenceDreMonth = computed<MonthlyDreItem | null>(() => {
    const months = this.dre()?.meses ?? [];
    if (months.length === 0) return null;
    const curYm = this.currentYearMonth();
    const closed = months.filter((m) => m.mes < curYm);
    return closed.length > 0 ? closed[closed.length - 1] : months[months.length - 1];
  });

  readonly pendingCount = computed(() => this.reconciliation()?.chavesPendentes.length ?? 0);

  /** Máximo absoluto das semanas para escalar o gráfico de barras da projeção 13 semanas. */
  readonly maxProjectionBar = computed(() => {
    const weeks = this.projection()?.semanas ?? [];
    let maxVal = 1;
    for (const w of weeks) {
      maxVal = Math.max(maxVal, Math.abs(w.entradasPrevistas), Math.abs(w.saidasPrevistas), Math.abs(w.saldoAcumulado));
    }
    return maxVal;
  });

  /** Resumo executivo em linguagem natural para leitura imediata. */
  readonly executiveSummary = computed(() => {
    const proj = this.projection();
    const refDre = this.referenceDreMonth();
    const wc = this.workingCapital();

    const caixaStatus: 'ok' | 'warn' | 'crit' =
      (proj?.semanasNegativas.length ?? 0) > 0
        ? 'crit'
        : (proj?.saldoMinimoProjetado ?? 0) < 100000
          ? 'warn'
          : 'ok';

    const caixaText =
      caixaStatus === 'crit'
        ? `Alerta: ${proj!.semanasNegativas.length} semana(s) com saldo negativo projetado (mínimo ${this.formatCompactBrl(proj!.saldoMinimoProjetado)} em ${proj!.semanaSaldoMinimo}).`
        : `Caixa positivo nas próximas 13 semanas, com piso projetado de ${this.formatCompactBrl(proj?.saldoMinimoProjetado)} em ${proj?.semanaSaldoMinimo || '—'}.`;

    const dreStatus: 'ok' | 'warn' | 'crit' =
      (refDre?.ebitda ?? 0) < 0 ? 'crit' : (refDre?.margemEbitdaPct ?? 0) < 8 ? 'warn' : 'ok';

    const dreText = refDre
      ? `Em ${this.formatMonthLabel(refDre.mes)}, a operação gerou ${this.formatCompactBrl(refDre.ebitda)} de EBITDA (${this.formatPct(refDre.margemEbitdaPct)}) e Margem Bruta de ${this.formatPct(refDre.margemBrutaPct)}.`
      : 'Sem dados fechados de DRE para o período selecionado.';

    const wcStatus: 'ok' | 'warn' | 'crit' =
      (wc?.cicloFinanceiroDias ?? 0) > 60 ? 'warn' : 'ok';

    const wcText = wc
      ? `Ciclo financeiro de ${wc.cicloFinanceiroDias} dias (PME ${wc.pmeDias}d + PMR ${wc.pmrDias}d − PMP ${wc.pmpDias}d), com NCG de ${this.formatCompactBrl(wc.ncg)}.`
      : 'Indicadores de capital de giro indisponíveis.';

    return {
      caixa: { status: caixaStatus, text: caixaText },
      dre: { status: dreStatus, text: dreText },
      wc: { status: wcStatus, text: wcText },
    };
  });

  ngOnInit(): void {
    this.loadAll();
  }

  selectTab(tab: FinanceViewTab): void {
    this.activeTab.set(tab);
  }

  toggleCashMonth(mes: string): void {
    const isClosing = this.expandedCashMonth() === mes;
    this.expandedCashMonth.set(isClosing ? null : mes);
    this.monthSearchTerm.set('');
    if (!isClosing && !this.monthMovementsCache()[mes]) {
      this.monthMovementsLoading.set(true);
      this.financeService.getAccountMovements(mes, undefined, 250).subscribe({
        next: (res) => {
          this.monthMovementsCache.update((prev) => ({ ...prev, [mes]: res.data }));
          this.monthMovementsLoading.set(false);
        },
        error: () => this.monthMovementsLoading.set(false),
      });
    }
  }

  toggleProjectionWeek(semana: string, inicio?: string, fim?: string): void {
    const isClosing = this.expandedProjectionWeek() === semana;
    this.expandedProjectionWeek.set(isClosing ? null : semana);
    this.weekSearchTerm.set('');
    if (!isClosing && inicio && fim && !this.weekTitlesCache()[semana]) {
      this.loadWeekTitles(semana, inicio, fim);
    }
  }

  private loadWeekTitles(semana: string, inicio: string, fim: string): void {
    this.weekTitlesLoading.set(true);
    this.financeService.getProjectionWeekTitles(inicio, fim, 250).subscribe({
      next: (res) => {
        this.weekTitlesCache.update((prev) => ({ ...prev, [semana]: res.data }));
        this.weekTitlesLoading.set(false);
      },
      error: () => this.weekTitlesLoading.set(false),
    });
  }

  /** Extrato unificado linha a linha (Entradas + Saídas em ordem cronológica) da semana projetada. */
  getUnifiedWeekStatement(wt: WeekTitlesData): Array<WeekTitleDetailItem & { tipo: 'ENTRADA' | 'SAIDA' }> {
    const filter = this.weekTypeFilter();
    const q = this.weekSearchTerm().trim().toLowerCase();
    const combined: Array<WeekTitleDetailItem & { tipo: 'ENTRADA' | 'SAIDA' }> = [
      ...(filter === 'SAIDA' ? [] : wt.entradas.map((e) => ({ ...e, tipo: 'ENTRADA' as const }))),
      ...(filter === 'ENTRADA' ? [] : wt.saidas.map((s) => ({ ...s, tipo: 'SAIDA' as const }))),
    ];
    const filtered = !q
      ? combined
      : combined.filter(
          (i) =>
            i.contraparte.toLowerCase().includes(q) ||
            i.categoria.toLowerCase().includes(q) ||
            i.complemento.toLowerCase().includes(q) ||
            i.documento.toLowerCase().includes(q) ||
            i.vencimento.includes(q),
        );
    return filtered.sort((a, b) => a.vencimento.localeCompare(b.vencimento) || Math.abs(b.valor) - Math.abs(a.valor));
  }

  filterMovements(items: AccountMovementItem[]): AccountMovementItem[] {
    const filter = this.monthTypeFilter();
    const q = this.monthSearchTerm().trim().toLowerCase();
    return items.filter((m) => {
      if (filter === 'ENTRADA' && m.valor < 0) return false;
      if (filter === 'SAIDA' && m.valor >= 0) return false;
      if (!q) return true;
      return (
        m.historico.toLowerCase().includes(q) ||
        m.complemento.toLowerCase().includes(q) ||
        m.conta.toLowerCase().includes(q) ||
        m.documento.toLowerCase().includes(q) ||
        m.data.includes(q)
      );
    });
  }

  getWeekEntries(week: { linhas?: Array<{ tipo: string; categoria: string; qtdTitulos: number; valor: number }> }, tipo: 'ENTRADA' | 'SAIDA') {
    return (week.linhas ?? []).filter((l) => l.tipo === tipo);
  }

  toggleOpexBreakdown(): void {
    this.showOpexBreakdown.update((v) => !v);
  }

  onScenarioChange(next: ProjectionScenario): void {
    this.scenario.set(next);
    this.financeService.getCashFlowProjection(13, next).subscribe({
      next: (res) => this.projection.set(res.data),
      error: () => this.errorMessage.set('Não foi possível atualizar a projeção de caixa.'),
    });
  }

  onRegimeChange(next: TaxRegime): void {
    this.regime.set(next);
    this.financeService.getIncomeStatement(undefined, undefined, next).subscribe({
      next: (res) => this.dre.set(res.data),
      error: () => this.errorMessage.set('Não foi possível recalcular a DRE para o regime selecionado.'),
    });
  }

  loadAll(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    forkJoin({
      cashFlow: this.financeService.getCashFlow(),
      projection: this.financeService.getCashFlowProjection(13, this.scenario()),
      dre: this.financeService.getIncomeStatement(undefined, undefined, this.regime()),
      balanceSheet: this.financeService.getBalanceSheet(),
      workingCapital: this.financeService.getWorkingCapital(),
      reconciliation: this.financeService.getReconciliation(),
    }).subscribe({
      next: (res) => {
        this.cashFlow.set(res.cashFlow.data);
        this.projection.set(res.projection.data);
        this.dre.set(res.dre.data);
        this.balanceSheet.set(res.balanceSheet.data);
        this.workingCapital.set(res.workingCapital.data);
        this.reconciliation.set(res.reconciliation.data);
        this.loading.set(false);
        const firstWeek = res.projection.data.semanas[0];
        if (firstWeek) {
          this.expandedProjectionWeek.set(firstWeek.semana);
          this.loadWeekTitles(firstWeek.semana, firstWeek.inicio, firstWeek.fim);
        }
        const months = res.cashFlow.data.meses;
        if (months.length > 0) {
          const latestMonth = months[months.length - 1].mes;
          this.expandedCashMonth.set(latestMonth);
          this.monthMovementsLoading.set(true);
          this.financeService.getAccountMovements(latestMonth, undefined, 250).subscribe({
            next: (mRes) => {
              this.monthMovementsCache.update((prev) => ({ ...prev, [latestMonth]: mRes.data }));
              this.monthMovementsLoading.set(false);
            },
            error: () => this.monthMovementsLoading.set(false),
          });
        }
      },
      error: () => {
        this.errorMessage.set('Não foi possível carregar as demonstrações financeiras. Tente novamente.');
        this.loading.set(false);
      },
    });
  }

  triggerAiClassification(): void {
    const pending = this.reconciliation()?.chavesPendentes ?? [];
    if (pending.length === 0 || this.aiLoading()) return;
    this.aiLoading.set(true);
    this.aiError.set(null);
    this.approvalFeedback.set(null);

    this.financeService.suggestClassifications(pending).subscribe({
      next: (res) => {
        this.aiModel.set(res.data.modelo);
        this.aiSuggestions.set(res.data.sugestoes.map((s) => ({ ...s })));
        this.aiLoading.set(false);
      },
      error: () => {
        this.aiError.set('O classificador gemini-4-hydrogen está indisponível no momento. Os itens permanecem em Não classificado.');
        this.aiLoading.set(false);
      },
    });
  }

  approveSuggestion(item: AiSuggestionItem): void {
    this.financeService
      .approveClassifications([
        {
          fonte: item.fonte,
          codigo: item.codigo,
          grupoDfc: item.grupoDfc,
          linhaDre: item.linhaDre,
          grupoBalanco: item.grupoBalanco,
        },
      ])
      .subscribe({
        next: (res) => {
          this.aiSuggestions.update((list) => list.filter((s) => s.chave !== item.chave));
          this.approvalFeedback.set(`Regra ${item.chave} salva (${res.data.destino}) e aplicada às demonstrações.`);
          this.loadAll();
        },
        error: () => {
          this.aiError.set('Não foi possível salvar a aprovação. Verifique os grupos selecionados.');
        },
      });
  }

  approveAllSuggestions(): void {
    const items = this.aiSuggestions();
    if (items.length === 0) return;
    this.aiError.set(null);
    this.financeService
      .approveClassifications(
        items.map((item) => ({
          fonte: item.fonte,
          codigo: item.codigo,
          grupoDfc: item.grupoDfc,
          linhaDre: item.linhaDre,
          grupoBalanco: item.grupoBalanco,
        })),
      )
      .subscribe({
        next: (res) => {
          this.aiSuggestions.set([]);
          this.approvalFeedback.set(
            `${res.data.salvas} classificações aprovadas e salvas (${res.data.destino}). Demonstrações atualizadas!`,
          );
          this.loadAll();
        },
        error: () => {
          this.aiError.set('Não foi possível aprovar em lote. Verifique se há algum grupo inválido.');
        },
      });
  }

  barWidthPct(value: number, maxRef: number): number {
    if (!maxRef || maxRef <= 0) return 0;
    return Math.min(100, Math.round((Math.abs(value) / maxRef) * 100));
  }

  shareOfTotal(part: number, total: number): string {
    if (!total || total === 0) return '0,0%';
    return `${((Math.abs(part) / Math.abs(total)) * 100).toFixed(1).replace('.', ',')}%`;
  }

  avPct(value: number, rol: number): string {
    if (!rol || rol === 0) return '—';
    return `${((value / rol) * 100).toFixed(1).replace('.', ',')}%`;
  }

  isPartialMonth(ym: string): boolean {
    return ym === this.currentYearMonth();
  }

  formatMonthLabel(ym: string): string {
    const [year, month] = ym.split('-');
    const names = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
    const idx = Number(month) - 1;
    return idx >= 0 && idx < 12 ? `${names[idx]}/${year.slice(2)}` : ym;
  }

  formatBrl(value: number | null | undefined): string {
    if (value === null || value === undefined) return 'Não disponível';
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(value);
  }

  formatCompactBrl(value: number | null | undefined): string {
    if (value === null || value === undefined) return '—';
    const abs = Math.abs(value);
    const sign = value < 0 ? '-' : '';
    if (abs >= 1_000_000) return `${sign}R$ ${(abs / 1_000_000).toFixed(2).replace('.', ',')} mi`;
    if (abs >= 1_000) return `${sign}R$ ${(abs / 1_000).toFixed(1).replace('.', ',')} mil`;
    return this.formatBrl(value);
  }

  formatPct(value: number | null | undefined): string {
    if (value === null || value === undefined) return '—';
    return `${value.toFixed(1).replace('.', ',')}%`;
  }
}
