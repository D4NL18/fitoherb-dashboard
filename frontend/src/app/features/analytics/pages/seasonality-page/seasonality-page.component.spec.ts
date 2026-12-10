import { ComponentFixture, TestBed, fakeAsync, tick } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, provideRouter } from '@angular/router';
import { SeasonalityPageComponent } from './seasonality-page.component';
import {
  MonthlySeasonalityPoint,
  SeasonalityAiInsightsResponse,
  SeasonalityResponse,
} from '../../models/seasonality.model';
import { CatalogListResponse } from '../../models/cross-sell.model';
import { catalogResponse } from '../../testing/cross-sell-test-data';

function createMonthlySeries(
  overrides: Partial<Record<number, Partial<MonthlySeasonalityPoint>>> = {},
): MonthlySeasonalityPoint[] {
  const monthNames = [
    'Janeiro',
    'Fevereiro',
    'Março',
    'Abril',
    'Maio',
    'Junho',
    'Julho',
    'Agosto',
    'Setembro',
    'Outubro',
    'Novembro',
    'Dezembro',
  ];

  return monthNames.map((nomeMes, index) => {
    const mes = index + 1;
    const indice = mes === 6 ? 1.42 : mes === 12 ? 0.65 : 1.0;
    const indiceEmpresa = mes === 6 ? 1.05 : mes === 12 ? 0.92 : 1.0;
    const base: MonthlySeasonalityPoint = {
      mes,
      nomeMes,
      indice,
      indiceBrutoProduto: Number((indice * indiceEmpresa).toFixed(2)),
      indiceEmpresa,
      confianca: mes === 11 || mes === 12 ? 'BAIXA' : 'ALTA',
      observacoesDisponiveis: mes === 11 || mes === 12 ? 1 : 2,
      razao2025: 1.02,
      razao2026: mes === 11 || mes === 12 ? null : 0.98,
      razoesPorAno:
        mes === 11 || mes === 12
          ? {
              '2025': { razaoProduto: 0.68, razaoEmpresa: 0.92, razaoRelativa: 0.65 },
            }
          : {
              '2025': { razaoProduto: 1.04, razaoEmpresa: 1.0, razaoRelativa: 1.02 },
              '2026': { razaoProduto: 0.98, razaoEmpresa: 1.0, razaoRelativa: 0.98 },
            },
      volumeLiquidoHistorico: 420,
      receitaLiquidaHistorica: 11970,
    };
    return { ...base, ...(overrides[mes] ?? {}) };
  });
}

function createSeasonalityResponse(
  sku = 1042,
  descricao = 'EXTRATO DE PROPOLIS 30ML',
  overrides: Partial<SeasonalityResponse['data']> = {},
): SeasonalityResponse {
  return {
    data: {
      produto: {
        codigo: sku,
        descricao,
        fornecedor: 'APIS FLORA',
        tipo: 'FITOTERAPICOS',
        estoque: 120,
        precoVenda: 28.5,
      },
      elegivel: true,
      forca: 'FORTE',
      motivoInsuficiencia: null,
      amplitude: 0.77,
      correlacaoYoy: 0.78,
      correlacaoComEmpresa: 0.21,
      percentilSazonalidade: 91.4,
      anosObservados: [2025, 2026],
      benchmarkPares: {
        escopo: 'CATEGORIA',
        nomeGrupo: 'FITOTERAPICOS',
        totalPares: 48,
        amplitudeMediana: 0.28,
        curvaMensal: [0.92, 0.94, 0.98, 1.02, 1.12, 1.16, 1.1, 1.04, 0.96, 0.94, 0.91, 0.91],
      },
      pico: {
        mesInicio: 5,
        mesFim: 7,
        nomePeriodo: 'Mai–Jul',
        indice: 1.42,
        confianca: 'ALTA',
      },
      vale: {
        mesInicio: 11,
        mesFim: 1,
        nomePeriodo: 'Nov–Jan',
        indice: 0.65,
        confianca: 'MEDIA',
      },
      serieMensal: createMonthlySeries({
        5: {
          indice: 1.4,
          indiceBrutoProduto: 1.47,
          indiceEmpresa: 1.05,
          confianca: 'ALTA',
          observacoesDisponiveis: 2,
          razao2025: 1.38,
          razao2026: 1.42,
          razoesPorAno: {
            '2025': { razaoProduto: 1.45, razaoEmpresa: 1.05, razaoRelativa: 1.38 },
            '2026': { razaoProduto: 1.49, razaoEmpresa: 1.05, razaoRelativa: 1.42 },
          },
          volumeLiquidoHistorico: 790,
          receitaLiquidaHistorica: 22515.0,
        },
      }),
      ...overrides,
    },
    meta: {
      timestamp: '2026-12-08T14:00:00Z',
      version: '2.0.0',
      dataReferencia: '2026-10-31',
    },
  };
}

function createAiInsightsResponse(
  sku = 1042,
  overrides: Partial<SeasonalityAiInsightsResponse['data']> = {},
): SeasonalityAiInsightsResponse {
  return {
    data: {
      sku,
      perfilProduto: {
        resumo: 'Extrato fluido de própolis verde 30ml em frasco conta-gotas.',
        principioAtivoOuComposicao: 'Extrato de própolis (flavonoides e compostos fenólicos)',
        finalidade: 'Auxílio à imunidade e alívio de irritações na garganta.',
        perfilConsumo: 'Compra recorrente em farmácias durante períodos mais frios.',
      },
      resumoSazonal:
        'Sazonalidade FORTE com pico consistente entre maio e julho (1,42x acima da curva da empresa).',
      fatoresExplicativos: [
        {
          categoria: 'CLIMA',
          titulo: 'Queda de temperatura no outono e inverno',
          descricao: 'Aumento de síndromes gripais eleva a procura por extratos de própolis.',
          mesesImpactados: [5, 6, 7],
          confiancaHipoteses: 'ALTA',
        },
        {
          categoria: 'MERCADO_PRODUTO',
          titulo: 'Reposição preventiva do varejo farmacêutico',
          descricao: 'Farmácias reforçam gôndolas antes da chegada das frentes frias.',
          mesesImpactados: [4, 5],
          confiancaHipoteses: 'MEDIA',
        },
      ],
      recomendacoes: [
        'Antecipar pedido com a APIS FLORA entre março e abril.',
        'Monitorar estoque mínimo durante junho e julho.',
      ],
      fontes: [
        {
          titulo: 'Boletim InfoGripe / Fiocruz',
          url: 'https://info.gripe.fiocruz.br/',
        },
      ],
      avisoMetodologico:
        'Índices medidos na base histórica da Fitoherb; explicações externas são hipóteses geradas por IA.',
      modelo: 'gemini-2.5-flash',
      cached: false,
      geradoEm: '2026-12-08T14:00:02.410Z',
      ...overrides,
    },
    meta: {
      timestamp: '2026-12-08T14:00:02.415Z',
      version: '2.0.0',
      dataReferencia: '2026-10-31',
    },
  };
}

function createSeasonalCatalogResponse(): CatalogListResponse {
  return catalogResponse([
    {
      codigo: 1042,
      descricao: 'EXTRATO DE PRÓPOLIS 30ML',
      fornecedor: 'APIS FLORA',
      estoque: 120,
      precoVenda: 28.5,
      forca: 'FORTE',
      amplitude: 0.77,
      mesPico: 'Mai–Jul',
      mesVale: 'Nov–Jan',
      faturamentoTotal: 145000,
      motivoInsuficiencia: null,
    },
    {
      codigo: 1001,
      descricao: 'CHA VERDE 100G',
      fornecedor: 'CATARINENSE',
      estoque: 42,
      precoVenda: 24.5,
      forca: 'MODERADA',
      amplitude: 0.34,
      mesPico: 'Jan–Mar',
      mesVale: 'Jul–Set',
      faturamentoTotal: 210000,
      motivoInsuficiencia: null,
    },
    {
      codigo: 1003,
      descricao: 'CAMOMILA P/ CHÁ 30G',
      fornecedor: 'CATARINENSE',
      estoque: 0,
      precoVenda: 12.9,
      forca: 'INSUFICIENTE',
      amplitude: 0,
      mesPico: null,
      mesVale: null,
      faturamentoTotal: 1800,
      motivoInsuficiencia: 'VENDA_ESPORADICA',
    },
    {
      codigo: 2002,
      descricao: 'WHEY 100% PURE GELATO 900G',
      fornecedor: 'INTEGRALMEDICA',
      estoque: 18,
      precoVenda: 159.9,
      forca: 'FRACA',
      amplitude: 0.14,
      mesPico: 'Out–Dez',
      mesVale: 'Abr–Jun',
      faturamentoTotal: 320000,
      motivoInsuficiencia: null,
    },
  ]);
}

describe('SeasonalityPageComponent', () => {
  let fixture: ComponentFixture<SeasonalityPageComponent>;
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SeasonalityPageComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(SeasonalityPageComponent);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  function initAndFlushCatalog(
    response: CatalogListResponse = createSeasonalCatalogResponse(),
  ): void {
    fixture.detectChanges();
    const catalogReq = httpMock.expectOne('/api/v1/analytics/products?includeSeasonality=true');
    catalogReq.flush(response);
    fixture.detectChanges();
  }

  function selectSkuAndFlush(
    sku = 1042,
    response: SeasonalityResponse = createSeasonalityResponse(sku),
  ): void {
    const comp = fixture.componentInstance as unknown as {
      selectProductBySku: (code: number) => void;
    };
    comp.selectProductBySku(sku);
    fixture.detectChanges();
    httpMock.expectOne(`/api/v1/analytics/seasonality/${sku}`).flush(response);
    fixture.detectChanges();
  }

  it('renderiza apenas a tabela unificada do catálogo com colunas de sazonalidade e copy P-107 atualizado', () => {
    initAndFlushCatalog();

    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.search-section')).toBeNull();
    expect(el.querySelector('.rankings-section')).toBeNull();
    expect(el.querySelector('app-product-catalog-explorer')).not.toBeNull();

    const text = el.textContent ?? '';
    expect(text).toContain('Catálogo e Sazonalidade de Produtos');
    expect(text).toContain('EXTRATO DE PRÓPOLIS 30ML');
    expect(text).toContain('WHEY 100% PURE GELATO 900G');
    expect(text).toContain('0,77x');
    expect(text).toContain('Mai–Jul');
    expect(text).toContain('Nov–Jan');
    expect(text).toContain('Venda esporádica (< 50% meses ativos)');

    const groupNames = Array.from(
      el.querySelectorAll('app-product-catalog-explorer .supplier-group-name'),
    ).map((node) => (node.textContent ?? '').trim());
    expect(groupNames).toEqual(['APIS FLORA', 'CATARINENSE', 'INTEGRALMEDICA']);
  });

  it('filtra por força sazonal e busca inteligente na tabela e retorna ao catálogo via botão voltar', () => {
    initAndFlushCatalog();

    const el = fixture.nativeElement as HTMLElement;
    const strengthSelect = el.querySelector(
      'app-product-catalog-explorer select[id$="-strength"]',
    ) as HTMLSelectElement;
    expect(strengthSelect).not.toBeNull();

    strengthSelect.value = 'measurable';
    strengthSelect.dispatchEvent(new Event('change'));
    fixture.detectChanges();
    expect(el.querySelectorAll('app-product-catalog-explorer tr.catalog-row').length).toBe(3);

    const searchInput = el.querySelector(
      'app-product-catalog-explorer input[type="search"]',
    ) as HTMLInputElement;
    searchInput.value = 'whey 100% gelato';
    searchInput.dispatchEvent(new Event('input'));
    fixture.detectChanges();

    const actionBtn = el.querySelector(
      'app-product-catalog-explorer .btn-row-action',
    ) as HTMLButtonElement;
    expect(actionBtn).toBeTruthy();
    expect(actionBtn.textContent?.trim()).toBe('Ver sazonalidade');
    actionBtn.click();
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/seasonality/2002')
      .flush(createSeasonalityResponse(2002, 'WHEY 100% PURE GELATO 900G'));
    fixture.detectChanges();

    expect(el.textContent).toContain('WHEY 100% PURE GELATO 900G');
    const backBtn = el.querySelector('.product-header .btn-back-catalog') as HTMLButtonElement;
    expect(backBtn).toBeTruthy();
    expect(backBtn.textContent?.trim()).toBe('← Voltar para tabela de produtos');

    backBtn.click();
    fixture.detectChanges();

    httpMock.expectNone('/api/v1/analytics/products?includeSeasonality=true');
    expect(el.querySelector('app-product-catalog-explorer')).toBeTruthy();
  });

  it('deve renderizar correlacaoYoy, faixa de benchmark comparativo e NÃO chamar IA automaticamente (C-15)', () => {
    initAndFlushCatalog();
    selectSkuAndFlush(1042, createSeasonalityResponse(1042));

    // C-15 / P-170: Zero chamada automática a /ai-insights ao selecionar SKU
    httpMock.expectNone((req) => req.url.includes('/ai-insights'));

    const el = fixture.nativeElement as HTMLElement;
    const text = el.textContent ?? '';
    expect(text).toContain('78%');
    expect(text).not.toContain('NaN%');
    expect(text).toContain('Base até 31/10/2026');
    expect(text).toContain('Confiança Baixa (1 ano)');
    expect(text).toContain('P91');
    expect(text).toContain('Comportamento próprio');
    expect(text).toContain('FITOTERAPICOS');
    expect(text).toContain('48 SKUs');
    expect(text).not.toContain('P-107');
  });

  it('deve habilitar botão de IA apenas em FORTE e MODERADA e desabilitar em FRACA e INSUFICIENTE sem disparar requisição', () => {
    initAndFlushCatalog();

    // FORTE -> habilitado
    selectSkuAndFlush(1042, createSeasonalityResponse(1042, 'PROPOLIS', { forca: 'FORTE' }));
    let aiBtn = fixture.nativeElement.querySelector('.btn-ai-investigate') as HTMLButtonElement;
    expect(aiBtn).toBeTruthy();
    expect(aiBtn.disabled).toBeFalse();

    // MODERADA -> habilitado
    selectSkuAndFlush(1001, createSeasonalityResponse(1001, 'CHA VERDE', { forca: 'MODERADA' }));
    aiBtn = fixture.nativeElement.querySelector('.btn-ai-investigate') as HTMLButtonElement;
    expect(aiBtn).toBeTruthy();
    expect(aiBtn.disabled).toBeFalse();

    // FRACA -> desabilitado com explicação
    selectSkuAndFlush(2002, createSeasonalityResponse(2002, 'WHEY', { forca: 'FRACA' }));
    aiBtn = fixture.nativeElement.querySelector('.btn-ai-investigate') as HTMLButtonElement;
    expect(aiBtn).toBeTruthy();
    expect(aiBtn.disabled).toBeTrue();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'habilitada apenas para produtos com sazonalidade moderada ou forte',
    );
    aiBtn.click();
    fixture.detectChanges();
    httpMock.expectNone((req) => req.url.includes('/ai-insights'));

    // INSUFICIENTE -> desabilitado com explicação
    selectSkuAndFlush(
      1003,
      createSeasonalityResponse(1003, 'CAMOMILA', {
        elegivel: false,
        forca: 'INSUFICIENTE',
        motivoInsuficiencia: 'HISTORICO_CURTO',
      }),
    );
    aiBtn = fixture.nativeElement.querySelector('.btn-ai-investigate') as HTMLButtonElement;
    expect(aiBtn).toBeTruthy();
    expect(aiBtn.disabled).toBeTrue();
    aiBtn.click();
    fixture.detectChanges();
    httpMock.expectNone((req) => req.url.includes('/ai-insights'));
  });

  it('deve disparar investigação por IA ao clicar manualmente, renderizar ficha completa, estado cacheado e limpar estado ao trocar SKU (C-16)', () => {
    initAndFlushCatalog();
    selectSkuAndFlush(1042, createSeasonalityResponse(1042));

    const el = fixture.nativeElement as HTMLElement;
    const aiBtn = el.querySelector('.btn-ai-investigate') as HTMLButtonElement;
    aiBtn.click();
    fixture.detectChanges();

    // Skeleton editorial durante o loading
    expect(el.querySelector('.ai-skeleton')).not.toBeNull();

    const aiReq = httpMock.expectOne('/api/v1/analytics/seasonality/1042/ai-insights');
    expect(aiReq.request.method).toBe('POST');
    expect(aiReq.request.body).toEqual({ forceRefresh: false });
    aiReq.flush(createAiInsightsResponse(1042, { cached: true }));
    fixture.detectChanges();

    expect(el.querySelector('.ai-skeleton')).toBeNull();
    const report = el.querySelector('.ai-report') as HTMLElement;
    expect(report).toBeTruthy();
    expect(report.textContent).toContain('Análise em cache');
    expect(report.textContent).toContain('Extrato fluido de própolis verde 30ml');
    expect(report.textContent).toContain('Queda de temperatura no outono e inverno');
    expect(report.textContent).toContain('Clima');
    expect(report.textContent).toContain('Mercado');
    expect(report.textContent).toContain('Antecipar pedido com a APIS FLORA');
    expect(report.textContent).toContain('Boletim InfoGripe / Fiocruz');

    // Trocar de SKU limpa o estado da IA e não chama /ai-insights automaticamente
    selectSkuAndFlush(1001, createSeasonalityResponse(1001, 'CHA VERDE', { forca: 'MODERADA' }));
    httpMock.expectNone((req) => req.url.includes('/ai-insights'));
    expect(el.querySelector('.ai-report')).toBeNull();
    expect(el.querySelector('.ai-invite-bar')).not.toBeNull();
  });

  it('deve renderizar estado empty quando IA retorna lista vazia de fatores explicativos', () => {
    initAndFlushCatalog();
    selectSkuAndFlush(1042, createSeasonalityResponse(1042));

    const el = fixture.nativeElement as HTMLElement;
    (el.querySelector('.btn-ai-investigate') as HTMLButtonElement).click();
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/seasonality/1042/ai-insights')
      .flush(createAiInsightsResponse(1042, { fatoresExplicativos: [] }));
    fixture.detectChanges();

    expect(el.querySelector('.ai-empty-factors')).not.toBeNull();
    expect(el.textContent).toContain('Nenhum fator externo predominante identificado');
  });

  it('deve isolar erros SEA-004 (503) e SEA-005 (429 com cooldown) na seção de IA sem afetar o gráfico (C-17, C-18)', fakeAsync(() => {
    initAndFlushCatalog();
    selectSkuAndFlush(1042, createSeasonalityResponse(1042));

    const el = fixture.nativeElement as HTMLElement;
    (el.querySelector('.btn-ai-investigate') as HTMLButtonElement).click();
    fixture.detectChanges();

    // C-17: SEA-004 (503)
    httpMock
      .expectOne('/api/v1/analytics/seasonality/1042/ai-insights')
      .flush(
        { error: { code: 'SEA-004', message: 'LLM indisponível', fields: [] } },
        { status: 503, statusText: 'Service Unavailable' },
      );
    fixture.detectChanges();

    expect(el.querySelector('.chart-card')).not.toBeNull();
    const errorBox = el.querySelector('.ai-error-box') as HTMLElement;
    expect(errorBox).toBeTruthy();
    expect(errorBox.textContent).toContain('temporariamente indisponível');

    // Tentar novamente -> simula SEA-005 (429) com cooldown de 60s
    const retryBtn = errorBox.querySelector('.btn-ai-retry') as HTMLButtonElement;
    expect(retryBtn.disabled).toBeFalse();
    retryBtn.click();
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/seasonality/1042/ai-insights')
      .flush(
        { error: { code: 'SEA-005', message: 'Rate limit', fields: [] } },
        { status: 429, statusText: 'Too Many Requests' },
      );
    fixture.detectChanges();

    const cooldownBtn = el.querySelector('.btn-ai-retry') as HTMLButtonElement;
    expect(cooldownBtn.disabled).toBeTrue();
    expect(cooldownBtn.textContent).toContain('Aguarde 60s');

    tick(60000);
    fixture.detectChanges();
    expect(cooldownBtn.disabled).toBeFalse();
    expect(cooldownBtn.textContent).toContain('Tentar novamente');
  }));

  it('deve alternar entre Relativo à Empresa e Produto vs Empresa e exibir ciclos multi-ano dinâmicos (2025, 2026, 2027)', () => {
    initAndFlushCatalog();
    const multiYearResponse = createSeasonalityResponse(1042, 'PROPOLIS 3 ANOS', {
      anosObservados: [2025, 2026, 2027],
      serieMensal: createMonthlySeries({
        5: {
          indice: 1.4,
          indiceBrutoProduto: 1.47,
          indiceEmpresa: 1.05,
          confianca: 'ALTA',
          observacoesDisponiveis: 3,
          razao2025: 1.38,
          razao2026: 1.42,
          razoesPorAno: {
            '2025': { razaoProduto: 1.45, razaoEmpresa: 1.05, razaoRelativa: 1.38 },
            '2026': { razaoProduto: 1.49, razaoEmpresa: 1.05, razaoRelativa: 1.42 },
            '2027': { razaoProduto: 1.47, razaoEmpresa: 1.05, razaoRelativa: 1.4 },
          },
          volumeLiquidoHistorico: 1120,
          receitaLiquidaHistorica: 31920,
        },
      }),
    });
    selectSkuAndFlush(1042, multiYearResponse);

    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelectorAll('.bar-fill-company').length).toBe(0);

    // Alterna para "Produto vs Empresa"
    const modeButtons = el.querySelectorAll('.chart-mode-toggle .mode-btn') as NodeListOf<HTMLButtonElement>;
    expect(modeButtons.length).toBe(2);
    modeButtons[1].click();
    fixture.detectChanges();

    expect(el.querySelectorAll('.bar-fill-company').length).toBe(12);
    expect(el.querySelector('.bars-row')?.classList.contains('is-compare-mode')).toBeTrue();

    // Seleciona Maio (índice 4) e verifica exibição dinâmica dos 3 anos
    const barButtons = el.querySelectorAll('.chart-bar-btn') as NodeListOf<HTMLButtonElement>;
    barButtons[4].click();
    fixture.detectChanges();

    const inspector = el.querySelector('.month-inspector') as HTMLElement;
    expect(inspector.textContent).toContain('Maio');
    expect(inspector.textContent).toContain('1,47x');
    expect(inspector.textContent).toContain('1,05x');
    expect(inspector.textContent).toContain('2025');
    expect(inspector.textContent).toContain('2026');
    expect(inspector.textContent).toContain('2027');
    expect(inspector.querySelectorAll('.year-chip').length).toBe(3);

    const unpinBtn = inspector.querySelector('.btn-unpin-month') as HTMLButtonElement;
    unpinBtn.click();
    fixture.detectChanges();
    expect(inspector.textContent).toContain('Passe o cursor, navegue com Tab ou selecione uma barra');
  });

  it('deve manter hover contínuo entre barras sem mouseleave individual e limpar apenas ao sair de .bars-row (P-173)', () => {
    initAndFlushCatalog();
    selectSkuAndFlush(1042, createSeasonalityResponse(1042));

    const el = fixture.nativeElement as HTMLElement;
    const barsRow = el.querySelector('.bars-row') as HTMLElement;
    const barButtons = el.querySelectorAll('.chart-bar-btn') as NodeListOf<HTMLButtonElement>;

    // Hover na barra de Maio (índice 4)
    barButtons[4].dispatchEvent(new MouseEvent('mouseenter'));
    fixture.detectChanges();
    expect(el.querySelector('.inspector-month')?.textContent?.trim()).toBe('Maio');

    // mouseleave na barra individual NÃO deve zerar o inspetor (evita flicker entre barras)
    barButtons[4].dispatchEvent(new MouseEvent('mouseleave'));
    fixture.detectChanges();
    expect(el.querySelector('.inspector-month')?.textContent?.trim()).toBe('Maio');

    // Passar para Junho atualiza diretamente sem voltar ao placeholder
    barButtons[5].dispatchEvent(new MouseEvent('mouseenter'));
    fixture.detectChanges();
    expect(el.querySelector('.inspector-month')?.textContent?.trim()).toBe('Junho');

    // Somente ao sair do container .bars-row o hover é limpo
    barsRow.dispatchEvent(new MouseEvent('mouseleave'));
    fixture.detectChanges();
    expect(el.querySelector('.inspector-month')).toBeNull();
    expect(el.querySelector('.inspector-placeholder')).not.toBeNull();
  });

  it('não deve marcar picos ou vales em série plana (amplitude === 0) e deve manter altura 0% para índice zero', () => {
    initAndFlushCatalog();

    const flatSeries = createMonthlySeries().map((m) =>
      m.mes === 12
        ? { ...m, indice: 0, indiceBrutoProduto: 0 }
        : { ...m, indice: 1.0, indiceBrutoProduto: 1.0 },
    );

    selectSkuAndFlush(
      1042,
      createSeasonalityResponse(1042, 'PRODUTO ESTAVEL', {
        amplitude: 0,
        forca: 'FRACA',
        pico: { mesInicio: 1, mesFim: 12, nomePeriodo: 'Jan–Dez', indice: 1.0, confianca: 'ALTA' },
        vale: { mesInicio: 1, mesFim: 12, nomePeriodo: 'Jan–Dez', indice: 1.0, confianca: 'ALTA' },
        serieMensal: flatSeries,
      }),
    );

    expect(fixture.nativeElement.querySelectorAll('.chart-bar-btn.is-peak').length).toBe(0);
    expect(fixture.nativeElement.querySelectorAll('.chart-bar-btn.is-valley').length).toBe(0);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Demanda uniforme ao longo dos 12 meses',
    );
    const zeroBars = fixture.nativeElement.querySelectorAll('.bar-fill.is-zero');
    expect(zeroBars.length).toBe(1);
    expect((zeroBars[0] as HTMLElement).style.height).toBe('0%');
  });

  it('deve exibir estado INSUFICIENTE com copy atualizado de 18 meses e 50% sem código interno (P-107)', () => {
    initAndFlushCatalog();

    selectSkuAndFlush(
      1003,
      createSeasonalityResponse(1003, 'CAMOMILA P/ CHÁ 30G', {
        elegivel: false,
        forca: 'INSUFICIENTE',
        motivoInsuficiencia: 'VENDA_ESPORADICA',
      }),
    );

    let banner = fixture.nativeElement.querySelector('.insufficient-banner') as HTMLElement;
    expect(banner).toBeTruthy();
    expect(banner.textContent).toContain('menos de 50% dos meses ativos');
    expect(banner.textContent).not.toContain('6 meses');
    expect(banner.textContent).not.toContain('P-107');

    selectSkuAndFlush(
      1004,
      createSeasonalityResponse(1004, 'LANCAMENTO NOVO', {
        elegivel: false,
        forca: 'INSUFICIENTE',
        motivoInsuficiencia: 'HISTORICO_CURTO',
      }),
    );

    banner = fixture.nativeElement.querySelector('.insufficient-banner') as HTMLElement;
    expect(banner.textContent).toContain('18 meses');
    expect(banner.textContent).not.toContain('12 meses');
  });

  it('deve cancelar requisição de produto anterior (switchMap) em seleções rápidas', () => {
    initAndFlushCatalog();

    const comp = fixture.componentInstance as unknown as {
      selectProductBySku: (sku: number) => void;
    };
    comp.selectProductBySku(1042);
    fixture.detectChanges();
    const req1 = httpMock.expectOne('/api/v1/analytics/seasonality/1042');

    comp.selectProductBySku(2002);
    fixture.detectChanges();
    const req2 = httpMock.expectOne('/api/v1/analytics/seasonality/2002');

    expect(req1.cancelled).toBeTrue();
    req2.flush(createSeasonalityResponse(2002, 'CHA VERDE ORGANICO'));
    fixture.detectChanges();

    expect((fixture.nativeElement as HTMLElement).textContent).toContain('CHA VERDE ORGANICO');
  });

  it('deve tratar erro SEA-001 (404) sem botão retry e tratar 503 com "Tentar novamente" e botão voltar à tabela', () => {
    initAndFlushCatalog();

    const comp = fixture.componentInstance as unknown as {
      selectProductBySku: (sku: number) => void;
    };
    comp.selectProductBySku(9999);
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/seasonality/9999')
      .flush(
        { error: { code: 'SEA-001', message: 'Not found', fields: ['sku'] } },
        { status: 404, statusText: 'Not Found' },
      );
    fixture.detectChanges();

    let banner = fixture.nativeElement.querySelector('.feedback-banner') as HTMLElement;
    expect(banner).toBeTruthy();
    expect(banner.textContent).toContain('Produto não encontrado');
    expect(banner.querySelector('.btn-retry')).toBeNull();
    expect(banner.querySelector('.btn-back-catalog')?.textContent).toContain(
      '← Voltar para tabela de produtos',
    );

    (banner.querySelector('.btn-back-catalog') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('app-product-catalog-explorer')).not.toBeNull();

    comp.selectProductBySku(1042);
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/seasonality/1042')
      .flush(
        { error: { code: 'ANL-001', message: 'Cache frio', fields: [] } },
        { status: 503, statusText: 'Service Unavailable' },
      );
    fixture.detectChanges();

    banner = fixture.nativeElement.querySelector('.feedback-banner') as HTMLElement;
    const retryBtn = banner.querySelector('.btn-retry') as HTMLButtonElement;
    expect(retryBtn).toBeTruthy();
    expect(retryBtn.textContent?.trim()).toBe('Tentar novamente');

    retryBtn.click();
    fixture.detectChanges();
    httpMock
      .expectOne('/api/v1/analytics/seasonality/1042')
      .flush(createSeasonalityResponse(1042));
    fixture.detectChanges();

    expect((fixture.nativeElement as HTMLElement).textContent).toContain('EXTRATO DE PROPOLIS 30ML');
  });
});

describe('SeasonalityPageComponent com Router (?sku=)', () => {
  let fixture: ComponentFixture<SeasonalityPageComponent>;
  let httpMock: HttpTestingController;
  let router: Router;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SeasonalityPageComponent],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    }).compileComponents();

    router = TestBed.inject(Router);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('deve carregar produto automaticamente quando ?sku= estiver presente e limpar URL ao voltar para a tabela', fakeAsync(() => {
    void router.navigateByUrl('/?sku=1042');
    tick();

    fixture = TestBed.createComponent(SeasonalityPageComponent);
    fixture.detectChanges();

    const productReq = httpMock.expectOne('/api/v1/analytics/seasonality/1042');
    productReq.flush(createSeasonalityResponse(1042));
    tick();
    fixture.detectChanges();

    expect((fixture.nativeElement as HTMLElement).textContent).toContain('SKU 1042');

    const backBtn = fixture.nativeElement.querySelector(
      '.product-header .btn-back-catalog',
    ) as HTMLButtonElement;
    backBtn.click();
    tick();
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/products?includeSeasonality=true')
      .flush(createSeasonalCatalogResponse());
    fixture.detectChanges();

    expect(router.url).not.toContain('sku=');
    expect(fixture.nativeElement.querySelector('app-product-catalog-explorer')).not.toBeNull();

    const rows = fixture.nativeElement.querySelectorAll(
      'app-product-catalog-explorer tr.catalog-row',
    ) as NodeListOf<HTMLTableRowElement>;
    rows[3].click();
    tick();
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/seasonality/2002')
      .flush(createSeasonalityResponse(2002, 'WHEY 100% PURE GELATO 900G'));
    tick();
    fixture.detectChanges();

    expect(router.url).toContain('sku=2002');
  }));

  it('deve exibir aviso sem chamar API de sazonalidade quando ?sku= na URL for inválido', fakeAsync(() => {
    void router.navigateByUrl('/?sku=abc');
    tick();

    fixture = TestBed.createComponent(SeasonalityPageComponent);
    fixture.detectChanges();

    httpMock
      .expectOne('/api/v1/analytics/products?includeSeasonality=true')
      .flush(createSeasonalCatalogResponse());
    tick();
    fixture.detectChanges();

    httpMock.expectNone((req) => req.url.includes('/seasonality/'));
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'código SKU informado na URL é inválido',
    );
    expect(fixture.nativeElement.querySelector('app-product-catalog-explorer')).not.toBeNull();
  }));
});
