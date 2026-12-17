import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import {
  AccountMovementItem,
  AccountMovementsData,
  AiSuggestionItem,
  BalanceSheetData,
  CashFlowProjectionData,
  DirectCashFlowData,
  IncomeStatementData,
  MonthlyDreItem,
  PendingClassificationKey,
  ProjectionScenario,
  ReconciliationData,
  TaxRegime,
  WeekTitleDetailItem,
  WeekTitlesData,
  WorkingCapitalData,
} from '../../models/finance.model';
import { FinanceService } from '../../services/finance.service';
import { FinanceHelpComponent } from '../../components/finance-help/finance-help.component';
import { FINANCE_HELP } from '../../utils/finance-help-copy';

export type FinanceViewTab = 'cash-flow' | 'dre' | 'balance-sheet';

@Component({
  selector: 'app-finance-page',
  standalone: true,
  imports: [CommonModule, FormsModule, FinanceHelpComponent],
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

  readonly cashFlowLoading = signal<boolean>(false);
  readonly projectionLoading = signal<boolean>(false);
  readonly dreLoading = signal<boolean>(false);
  readonly balanceSheetLoading = signal<boolean>(false);
  readonly workingCapitalLoading = signal<boolean>(false);
  readonly reconciliationLoading = signal<boolean>(false);

  /** Loading inicial apenas da aba Fluxo de Caixa quando ainda não há dados em tela. */
  readonly loading = computed<boolean>(
    () => (this.cashFlowLoading() || this.projectionLoading()) && !this.cashFlow() && !this.projection(),
  );
  /** Indica se a aba ativa está em atualização (usado para desabilitar botão de refresh). */
  readonly isAnyTabLoading = computed<boolean>(
    () =>
      this.cashFlowLoading() ||
      this.projectionLoading() ||
      this.dreLoading() ||
      this.balanceSheetLoading() ||
      this.workingCapitalLoading(),
  );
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

  // Estados da classificação automática por IA em segundo plano (sob mudança)
  readonly aiLoading = signal<boolean>(false);
  readonly aiSuggestions = signal<AiSuggestionItem[]>([]);
  private lastClassifiedSignature: string | null = null;
  private classifiedFingerprints = new Map<string, string>();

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
      : this.dreLoading()
        ? 'Carregando resultado operacional (DRE)...'
        : 'Abra a aba DRE Gerencial para consultar o resultado operacional.';

    const wcStatus: 'ok' | 'warn' | 'crit' =
      (wc?.cicloFinanceiroDias ?? 0) > 60 ? 'warn' : 'ok';

    const wcText = wc
      ? `Ciclo financeiro de ${wc.cicloFinanceiroDias} dias (PME ${wc.pmeDias}d + PMR ${wc.pmrDias}d − PMP ${wc.pmpDias}d), com NCG de ${this.formatCompactBrl(wc.ncg)}.`
      : this.workingCapitalLoading()
        ? 'Carregando indicadores de capital de giro...'
        : 'Abra a aba Balanço & Giro para consultar o ciclo financeiro.';

    return {
      caixa: { status: caixaStatus, text: caixaText },
      dre: { status: dreStatus, text: dreText },
      wc: { status: wcStatus, text: wcText },
    };
  });

  ngOnInit(): void {
    this.loadTab(this.activeTab(), false);
    this.loadReconciliation(false);
  }

  selectTab(tab: FinanceViewTab): void {
    this.activeTab.set(tab);
    this.loadTab(tab, false);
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

  private loadWeekTitles(semana: string, inicio: string, fim: string, forceRefresh = false): void {
    this.weekTitlesLoading.set(true);
    this.financeService.getProjectionWeekTitles(inicio, fim, 250, forceRefresh).subscribe({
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
    this.loadProjection(false);
  }

  onRegimeChange(next: TaxRegime): void {
    this.regime.set(next);
    this.loadDre(false);
  }

  /**
   * Atualiza os dados financeiros invalidando o cache e recarregando imediatamente
   * apenas a aba ativa (as demais abas serão recarregadas sob demanda ao serem abertas).
   */
  loadAll(): void {
    this.errorMessage.set(null);
    this.financeService.invalidateCache?.();
    this.monthMovementsCache.set({});
    this.weekTitlesCache.set({});

    const current = this.activeTab();
    if (current !== 'cash-flow') {
      this.cashFlow.set(null);
      this.projection.set(null);
    }
    if (current !== 'dre') {
      this.dre.set(null);
    }
    if (current !== 'balance-sheet') {
      this.balanceSheet.set(null);
      this.workingCapital.set(null);
    }

    this.loadTab(current, true);
    this.loadReconciliation(true);
  }

  private loadTab(tab: FinanceViewTab, forceRefresh: boolean): void {
    this.errorMessage.set(null);
    switch (tab) {
      case 'cash-flow':
        if (forceRefresh || !this.cashFlow()) {
          this.loadCashFlow(forceRefresh);
        }
        if (forceRefresh || !this.projection()) {
          this.loadProjection(forceRefresh);
        }
        break;
      case 'dre':
        if (forceRefresh || !this.dre()) {
          this.loadDre(forceRefresh);
        }
        break;
      case 'balance-sheet':
        if (forceRefresh || !this.balanceSheet()) {
          this.loadBalanceSheet(forceRefresh);
        }
        if (forceRefresh || !this.workingCapital()) {
          this.loadWorkingCapital(forceRefresh);
        }
        break;
    }
  }

  private loadCashFlow(forceRefresh: boolean): void {
    this.cashFlowLoading.set(true);
    this.financeService.getCashFlow(undefined, undefined, forceRefresh).subscribe({
      next: (res) => {
        this.cashFlow.set(res.data);
        this.cashFlowLoading.set(false);
        const months = res.data.meses;
        if (months.length > 0) {
          const latestMonth = months[months.length - 1].mes;
          this.expandedCashMonth.set(latestMonth);
          if (forceRefresh || !this.monthMovementsCache()[latestMonth]) {
            this.monthMovementsLoading.set(true);
            this.financeService.getAccountMovements(latestMonth, undefined, 250, forceRefresh).subscribe({
              next: (mRes) => {
                this.monthMovementsCache.update((prev) => ({ ...prev, [latestMonth]: mRes.data }));
                this.monthMovementsLoading.set(false);
              },
              error: () => this.monthMovementsLoading.set(false),
            });
          }
        }
      },
      error: () => {
        this.errorMessage.set('Não foi possível carregar o fluxo de caixa. Tente novamente.');
        this.cashFlowLoading.set(false);
      },
    });
  }

  private loadProjection(forceRefresh: boolean): void {
    this.projectionLoading.set(true);
    this.financeService.getCashFlowProjection(13, this.scenario(), forceRefresh).subscribe({
      next: (res) => {
        this.projection.set(res.data);
        this.projectionLoading.set(false);
        const firstWeek = res.data.semanas[0];
        if (firstWeek) {
          this.expandedProjectionWeek.set(firstWeek.semana);
          if (forceRefresh || !this.weekTitlesCache()[firstWeek.semana]) {
            this.loadWeekTitles(firstWeek.semana, firstWeek.inicio, firstWeek.fim, forceRefresh);
          }
        }
      },
      error: () => {
        this.errorMessage.set('Não foi possível atualizar a projeção de caixa.');
        this.projectionLoading.set(false);
      },
    });
  }

  private loadDre(forceRefresh: boolean): void {
    this.dreLoading.set(true);
    this.financeService.getIncomeStatement(undefined, undefined, this.regime(), forceRefresh).subscribe({
      next: (res) => {
        this.dre.set(res.data);
        this.dreLoading.set(false);
      },
      error: () => {
        this.errorMessage.set('Não foi possível carregar a DRE para o regime selecionado.');
        this.dreLoading.set(false);
      },
    });
  }

  private loadBalanceSheet(forceRefresh: boolean): void {
    this.balanceSheetLoading.set(true);
    this.financeService.getBalanceSheet(forceRefresh).subscribe({
      next: (res) => {
        this.balanceSheet.set(res.data);
        this.balanceSheetLoading.set(false);
      },
      error: () => {
        this.errorMessage.set('Não foi possível carregar o Balanço Patrimonial.');
        this.balanceSheetLoading.set(false);
      },
    });
  }

  private loadWorkingCapital(forceRefresh: boolean): void {
    this.workingCapitalLoading.set(true);
    this.financeService.getWorkingCapital(forceRefresh).subscribe({
      next: (res) => {
        this.workingCapital.set(res.data);
        this.workingCapitalLoading.set(false);
      },
      error: () => {
        this.errorMessage.set('Não foi possível carregar os indicadores de Capital de Giro.');
        this.workingCapitalLoading.set(false);
      },
    });
  }

  private loadReconciliation(forceRefresh: boolean): void {
    this.reconciliationLoading.set(true);
    this.financeService.getReconciliation(undefined, undefined, forceRefresh).subscribe({
      next: (res) => {
        this.reconciliation.set(res.data);
        this.reconciliationLoading.set(false);
        this.maybeRunAutoAiClassification(res.data.chavesPendentes ?? []);
      },
      error: () => {
        this.reconciliationLoading.set(false);
      },
    });
  }

  private entryFingerprint(p: PendingClassificationKey): string {
    return `${p.descricaoSanitizada}|${p.tipoMovimento}`;
  }

  private computePendingSignature(pending: PendingClassificationKey[]): string {
    return pending
      .map((p) => `${p.chave}|${this.entryFingerprint(p)}`)
      .sort((a, b) => a.localeCompare(b))
      .join(';;');
  }

  private maybeRunAutoAiClassification(pending: PendingClassificationKey[]): void {
    if (pending.length === 0) {
      this.aiSuggestions.set([]);
      this.lastClassifiedSignature = null;
      this.classifiedFingerprints.clear();
      return;
    }

    const signature = this.computePendingSignature(pending);
    const pendingKeySet = new Set(pending.map((p) => p.chave));
    const existingByKey = new Map(this.aiSuggestions().map((s) => [s.chave, s]));
    const allAlreadyCovered = pending.every((p) => {
      const existing = existingByKey.get(p.chave);
      return (
        existing !== undefined &&
        this.classifiedFingerprints.get(p.chave) === this.entryFingerprint(p)
      );
    });

    if (allAlreadyCovered) {
      if (this.aiSuggestions().length !== pending.length) {
        this.aiSuggestions.update((list) => list.filter((s) => pendingKeySet.has(s.chave)));
      }
      this.lastClassifiedSignature = signature;
      return;
    }

    if (signature === this.lastClassifiedSignature || this.aiLoading()) {
      return;
    }

    this.runAiClassification(pending, signature);
  }

  private runAiClassification(pending: PendingClassificationKey[], signature: string): void {
    this.aiLoading.set(true);

    this.financeService.suggestClassifications(pending).subscribe({
      next: (res) => {
        const suggestions = res.data.sugestoes.map((s) => ({ ...s }));
        this.lastClassifiedSignature = signature;
        this.classifiedFingerprints = new Map(pending.map((p) => [p.chave, this.entryFingerprint(p)]));

        const autoApprovable = suggestions.filter((s) => s.grupoDfc !== 'NAO_CLASSIFICADO');
        const remaining = suggestions.filter((s) => s.grupoDfc === 'NAO_CLASSIFICADO');

        if (autoApprovable.length === 0) {
          this.aiSuggestions.set(suggestions);
          this.aiLoading.set(false);
          return;
        }

        // Aplica automaticamente as chaves classificadas pela IA no overlay (sem exigir clique manual)
        this.financeService
          .approveClassifications(
            autoApprovable.map((item) => ({
              fonte: item.fonte,
              codigo: item.codigo,
              grupoDfc: item.grupoDfc,
              linhaDre: item.linhaDre,
              grupoBalanco: item.grupoBalanco,
            })),
          )
          .subscribe({
            next: () => {
              this.aiSuggestions.set(remaining);
              this.aiLoading.set(false);
              this.loadAll();
            },
            error: () => {
              this.aiSuggestions.set(suggestions);
              this.aiLoading.set(false);
            },
          });
      },
      error: () => {
        this.aiLoading.set(false);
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
