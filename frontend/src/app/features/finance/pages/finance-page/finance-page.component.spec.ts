import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { FinancePageComponent } from './finance-page.component';
import { FinanceService } from '../../services/finance.service';

describe('FinancePageComponent', () => {
  const mockMeta = {
    version: '1.0.0',
    gerencial: true,
    aviso: 'Gerencial — não contábil',
    generatedAt: '2026-12-09T12:00:00Z',
    company: 1,
  };

  let serviceSpy: jasmine.SpyObj<FinanceService>;

  beforeEach(async () => {
    serviceSpy = jasmine.createSpyObj<FinanceService>('FinanceService', [
      'getCashFlow',
      'getCashFlowProjection',
      'getProjectionWeekTitles',
      'getAccountMovements',
      'getIncomeStatement',
      'getBalanceSheet',
      'getWorkingCapital',
      'getReconciliation',
      'suggestClassifications',
      'approveClassifications',
      'invalidateCache',
    ]);

    serviceSpy.getProjectionWeekTitles.and.returnValue(
      of({ meta: mockMeta, data: { inicio: '2026-12-07', fim: '2026-12-13', entradas: [], saidas: [] } }),
    );
    serviceSpy.getAccountMovements.and.returnValue(
      of({ meta: mockMeta, data: { mes: '2026-11', totalRegistros: 0, movimentacoes: [] } }),
    );

    serviceSpy.getCashFlow.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          periodo: { from: '2026-11', to: '2026-11' },
          saldoAtualContas: 500000,
          contas: [{ id: 1, descricao: 'CAIXA', saldo: 500000, ultimaMovimentacao: '2026-12-09' }],
          meses: [
            {
              mes: '2026-11',
              saldoInicial: 450000,
              fco: 50000,
              fci: 0,
              fcf: 0,
              naoClassificado: 0,
              variacaoLiquida: 50000,
              saldoFinal: 500000,
              percentualNaoClassificado: 0,
              alertaNaoClassificado: false,
              linhas: [],
            },
          ],
          controleReconciliacao: {
            saldoCalculado: 500000,
            saldoBancario: 500000,
            diferenca: 0,
            tolerancia: 1,
            fechou: true,
          },
        },
      }),
    );

    serviceSpy.getCashFlowProjection.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          cenario: 'nominal',
          saldoInicial: 500000,
          saldoMinimoProjetado: 480000,
          semanaSaldoMinimo: '2026-W50',
          semanasNegativas: [],
          parametrosConservador: { atrasoMedioDias: 0, haircutInadimplenciaPct: 0 },
          semanas: [
            {
              semana: '2026-W50',
              inicio: '2026-12-07',
              fim: '2026-12-13',
              entradasPrevistas: 100000,
              saidasPrevistas: -120000,
              saldoLiquidoSemana: -20000,
              saldoAcumulado: 480000,
              alertaNegativo: false,
            },
          ],
        },
      }),
    );

    serviceSpy.getIncomeStatement.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          regimeTributario: 'presumido',
          metodoCmv: 'CustoPro_Mov',
          premissas: ['Gerencial'],
          meses: [
            {
              mes: '2026-11',
              receitaBruta: 1000000,
              devolucoes: -10000,
              impostosSobreVendas: -150000,
              receitaLiquida: 840000,
              cmv: -500000,
              lucroBruto: 340000,
              margemBrutaPct: 40.48,
              despesasOperacionais: {
                comerciais: -40000,
                logisticas: -50000,
                administrativas: -60000,
                pessoal: -80000,
                naoClassificadas: 0,
                total: -230000,
              },
              ebitda: 110000,
              margemEbitdaPct: 13.1,
              depreciacaoAmortizacao: 0,
              ebit: 110000,
              resultadoFinanceiro: -5000,
              lair: 105000,
              irpjCsllEstimado: -28476,
              lucroLiquido: 76524,
              margemLiquidaPct: 9.11,
              variacaoMomReceitaPct: 5,
              variacaoYoyReceitaPct: 10,
              percentualNaoClassificado: 0,
              alertaNaoClassificado: false,
            },
          ],
        },
      }),
    );

    serviceSpy.getBalanceSheet.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          dataReferencia: '2026-12-09',
          origemHistorico: 'POSICAO_ATUAL',
          ativo: {
            circulante: {
              caixaEBancos: 500000,
              contasAReceberBruto: 800000,
              pddEstimada: -40000,
              contasAReceberLiquido: 760000,
              estoques: 600000,
              tributosARecuperar: 0,
              total: 1860000,
            },
            naoCirculante: { imobilizado: null, nota: 'Não disponível no MVP' },
            totalAtivo: 1860000,
          },
          passivo: {
            circulante: { fornecedores: 900000, obrigacoesFiscais: 0, total: 900000 },
            naoCirculante: { emprestimosFinanciamentos: null, nota: 'Não disponível no MVP' },
            totalPassivo: 900000,
          },
          patrimonioLiquidoGerencial: {
            valorResiduo: 960000,
            rotulo: 'PL Gerencial (Resíduo: Ativo − Passivo)',
            capitalSocial: null,
          },
          equacaoFechada: true,
          agingRecebiveis: [],
        },
      }),
    );

    serviceSpy.getWorkingCapital.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          dataReferencia: '2026-12-09',
          janelaDias: 90,
          pmrDias: 30,
          pmpDias: 30,
          pmeDias: 45,
          cicloOperacionalDias: 75,
          cicloFinanceiroDias: 45,
          ativoCirculanteOperacional: 1360000,
          passivoCirculanteOperacional: 900000,
          ncg: 460000,
        },
      }),
    );

    serviceSpy.getReconciliation.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          controleSaldoBancario: {
            saldoCalculado: 500000,
            saldoBancario: 500000,
            diferenca: 0,
            tolerancia: 1,
            fechou: true,
          },
          reconciliacaoDfcDre: [],
          percentualNaoClassificado: 3.5,
          alertaNaoClassificado: true,
          chavesPendentes: [
            {
              chave: 'HISTORICO:20112',
              fonte: 'HISTORICO',
              codigo: 20112,
              descricaoSanitizada: 'DIVERSOS',
              tipoMovimento: 'SAIDA',
              ocorrencias: 10,
              valorTotalAbsoluto: 15000,
            },
          ],
        },
      }),
    );

    serviceSpy.suggestClassifications.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          modelo: 'gemini-4-hydrogen',
          sugestoes: [
            {
              chave: 'HISTORICO:20112',
              fonte: 'HISTORICO',
              codigo: 20112,
              descricaoSanitizada: 'DIVERSOS',
              demonstracao: 'DRE',
              grupoDfc: 'FCO',
              linhaDre: 'administrativas',
              grupoBalanco: 'passivo_circulante_outros',
              confianca: 'MEDIA',
              justificativa: 'Despesa administrativa genérica.',
              status: 'PENDENTE_APROVACAO',
            },
          ],
        },
      }),
    );

    serviceSpy.approveClassifications.and.returnValue(of({ meta: mockMeta, data: { salvas: 1, destino: 'local' } }));

    await TestBed.configureTestingModule({
      imports: [FinancePageComponent],
      providers: [{ provide: FinanceService, useValue: serviceSpy }],
    }).compileComponents();
  });

  it('deve classificar e aplicar automaticamente sugestões da IA ao abrir o Financeiro sem duplicar ao trocar de aba', () => {
    let approved = false;
    serviceSpy.getReconciliation.and.callFake(() =>
      of({
        meta: mockMeta,
        data: {
          controleSaldoBancario: {
            saldoInicial: 500000,
            variacaoPeriodo: 0,
            saldoCalculado: 500000,
            saldoBancario: 500000,
            diferenca: 0,
            tolerancia: 1,
            fechou: true,
          },
          reconciliacaoDfcDre: [],
          percentualNaoClassificado: approved ? 0 : 3.5,
          alertaNaoClassificado: !approved,
          chavesPendentes: approved
            ? []
            : [
                {
                  chave: 'HISTORICO:20112',
                  fonte: 'HISTORICO',
                  codigo: 20112,
                  descricaoSanitizada: 'DIVERSOS',
                  tipoMovimento: 'SAIDA',
                  ocorrencias: 10,
                  valorTotalAbsoluto: 15000,
                },
              ],
        },
      }),
    );
    serviceSpy.approveClassifications.and.callFake(() => {
      approved = true;
      return of({ meta: mockMeta, data: { salvas: 1, destino: 'local' } });
    });

    const fixture = TestBed.createComponent(FinancePageComponent);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;

    expect(el.textContent).toContain('Financeiro Gerencial');
    expect(el.textContent).toContain('Projeção de Caixa — Próximas 13 Semanas');
    expect(serviceSpy.getIncomeStatement).not.toHaveBeenCalled();
    expect(serviceSpy.getBalanceSheet).not.toHaveBeenCalled();
    expect(serviceSpy.getWorkingCapital).not.toHaveBeenCalled();
    // Classificação e aplicação no overlay acontecem automaticamente ao abrir o Financeiro
    expect(serviceSpy.suggestClassifications).toHaveBeenCalledTimes(1);
    expect(serviceSpy.approveClassifications).toHaveBeenCalledTimes(1);
    expect(fixture.componentInstance.pendingCount()).toBe(0);

    fixture.componentInstance.selectTab('dre');
    fixture.detectChanges();
    expect(serviceSpy.getIncomeStatement).toHaveBeenCalledTimes(1);
    expect(el.textContent).toContain('DRE Gerencial — Cascata Vertical');

    fixture.componentInstance.selectTab('balance-sheet');
    fixture.detectChanges();
    expect(serviceSpy.getBalanceSheet).toHaveBeenCalledTimes(1);
    expect(serviceSpy.getWorkingCapital).toHaveBeenCalledTimes(1);
    expect(el.textContent).toContain('Equação do Ciclo Financeiro');

    // Aba 4 (Classificação IA & Reconciliação) não existe mais na barra de abas
    expect(el.textContent).not.toContain('Classificação IA & Reconciliação');
    expect(serviceSpy.suggestClassifications).toHaveBeenCalledTimes(1);
  });

  it('não deve chamar a LLM quando não houver pendências de classificação ao abrir o Financeiro', () => {
    serviceSpy.getReconciliation.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          controleSaldoBancario: {
            saldoInicial: 500000,
            variacaoPeriodo: 0,
            saldoCalculado: 500000,
            saldoBancario: 500000,
            diferenca: 0,
            tolerancia: 1,
            fechou: true,
          },
          reconciliacaoDfcDre: [],
          percentualNaoClassificado: 0,
          alertaNaoClassificado: false,
          chavesPendentes: [],
        },
      }),
    );

    const fixture = TestBed.createComponent(FinancePageComponent);
    fixture.detectChanges();

    expect(serviceSpy.getReconciliation).toHaveBeenCalledTimes(1);
    expect(serviceSpy.suggestClassifications).not.toHaveBeenCalled();
    expect(serviceSpy.approveClassifications).not.toHaveBeenCalled();
    expect(fixture.componentInstance.aiSuggestions().length).toBe(0);
  });

  it('deve manter itens NAO_CLASSIFICADO visíveis para ajuste manual sem auto-aprovar', () => {
    serviceSpy.suggestClassifications.and.returnValue(
      of({
        meta: mockMeta,
        data: {
          modelo: 'gemini-4-hydrogen',
          sugestoes: [
            {
              chave: 'HISTORICO:20112',
              fonte: 'HISTORICO',
              codigo: 20112,
              descricaoSanitizada: 'DIVERSOS',
              demonstracao: 'DRE',
              grupoDfc: 'NAO_CLASSIFICADO',
              linhaDre: 'nao_classificadas',
              grupoBalanco: 'nao_classificado',
              confianca: 'BAIXA',
              justificativa: 'Indecifrável.',
              status: 'PENDENTE_APROVACAO',
            },
          ],
        },
      }),
    );

    const fixture = TestBed.createComponent(FinancePageComponent);
    fixture.detectChanges();

    expect(serviceSpy.suggestClassifications).toHaveBeenCalledTimes(1);
    expect(serviceSpy.approveClassifications).not.toHaveBeenCalled();
    expect(fixture.componentInstance.aiSuggestions().length).toBe(1);
  });
});
