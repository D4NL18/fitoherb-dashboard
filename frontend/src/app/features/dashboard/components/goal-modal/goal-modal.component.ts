/**
 * Modal de meta de faturamento (P-185, P-188): navegação por mês, até 5 referências, 3 sugestões com ±1 p.p.,
 * campo de moeda com feedback por dia útil e tratamento do conflito 409 (DSH-003). A lógica vive no `GoalEditorStore`.
 */
import { ChangeDetectionStrategy, Component, ElementRef, OnInit, computed, effect, inject, input, output, viewChild } from '@angular/core';
import { DshCompactMoneyPipe, DshMoneyPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { GoalEditorStore } from '../../store/goal-editor.store';
import { monthLabel } from '../../utils/dashboard-dates';
import { isAdjustableSuggestion, buildReferenceRows, isValidGoalValue, suggestionLabel } from '../../utils/goal-editor';
import { BlockErrorComponent } from '../block-error/block-error.component';
import { ModalShellComponent } from '../modal-shell/modal-shell.component';

@Component({
  selector: 'app-dsh-goal-modal',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ModalShellComponent, BlockErrorComponent, DshMoneyPipe, DshCompactMoneyPipe, DshPercentPipe],
  providers: [GoalEditorStore],
  styleUrl: './goal-modal.component.scss',
  template: `
    <app-dsh-modal title="Meta de faturamento" (closed)="closed.emit()">
      <div class="month-nav" role="group" aria-label="Mês da meta">
        <button type="button" class="dsh-btn is-small" aria-label="Mês anterior" (click)="editor.shiftMonth(-1)">◀</button>
        <strong class="month-nav__label" aria-live="polite">{{ monthText() }}</strong>
        <button type="button" class="dsh-btn is-small" aria-label="Próximo mês" (click)="editor.shiftMonth(1)">▶</button>
      </div>

      @if (editor.loadError(); as error) {
        <app-dsh-block-error [error]="error" [isRetrying]="editor.isLoading()" (retry)="editor.shiftMonth(0)" />
      }

      @if (editor.isLoading()) {
        <div class="skeleton" aria-busy="true" aria-label="Carregando referências">
          <span class="skeleton-box dsh-skel is-row"></span>
          <span class="skeleton-box dsh-skel is-row"></span>
          <span class="skeleton-box dsh-skel is-row"></span>
        </div>
      } @else if (editor.data()) {
        <section aria-labelledby="dsh-goal-refs">
          <h3 id="dsh-goal-refs" class="section-title">Referências</h3>
          <ul class="refs">
            @for (row of references(); track row.label) {
              <li class="refs__row">
                <span>{{ row.label }}</span>
                <span class="refs__value dsh-num">{{ row.value }}@if (row.note) { <span class="dsh-caption"> ({{ row.note }})</span> }</span>
              </li>
            } @empty {
              <li class="dsh-muted">Sem histórico para este mês.</li>
            }
          </ul>
        </section>

        <section aria-labelledby="dsh-goal-sugs">
          <h3 id="dsh-goal-sugs" class="section-title">Sugestões (clique para usar)</h3>
          <ul class="sugs">
            @for (s of editor.suggestions(); track s.id) {
              <li class="sug">
                <button type="button" class="dsh-chip sug__use" (click)="editor.applySuggestion(s)">
                  {{ label(s) }} <strong class="dsh-num">{{ s.value | dshCompactMoney }}</strong>
                </button>
                @if (isAdjustable(s)) {
                  <span class="sug__step" role="group" [attr.aria-label]="'Ajustar percentual de ' + s.label">
                    <button type="button" class="dsh-btn is-small" aria-label="Reduzir 1 ponto percentual" (click)="editor.adjust(s.id, -1)">−</button>
                    <button type="button" class="dsh-btn is-small" aria-label="Aumentar 1 ponto percentual" (click)="editor.adjust(s.id, 1)">+</button>
                  </span>
                }
              </li>
            }
          </ul>
        </section>

        @if (editor.conflict(); as conflict) {
          <div class="dsh-alert is-warning" role="alert">
            <div class="dsh-alert__body">
              A meta foi alterada por outra pessoa@if (conflict.currentValue !== null) { ({{ conflict.currentValue | dshMoney }}) }. Usar a nova ou sobrescrever?
            </div>
            <div class="conflict__actions">
              <button type="button" class="dsh-btn is-small" (click)="editor.useCurrentFromConflict()">Usar a nova</button>
              <button type="button" class="dsh-btn is-small is-primary" (click)="editor.overwriteFromConflict()">Sobrescrever</button>
            </div>
          </div>
        }
        @if (editor.saveError(); as saveError) {
          <app-dsh-block-error [error]="saveError" [isRetrying]="editor.isSaving()" (retry)="editor.save()" />
        }

        <div class="field">
          <label class="field__label" for="dsh-goal-input">Meta de {{ monthText() }}</label>
          <span class="field__control">
            <span class="field__prefix" aria-hidden="true">R$</span>
            <input
              #goalInput
              id="dsh-goal-input"
              class="dsh-input field__input"
              type="text"
              inputmode="decimal"
              autocomplete="off"
              [value]="editor.inputText()"
              [attr.aria-invalid]="hasInputError() ? 'true' : null"
              aria-describedby="dsh-goal-feedback"
              (input)="onInput($event)"
            />
          </span>
          @if (hasInputError()) {
            <p class="dsh-field-error" role="alert">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
              Informe um valor maior que zero e até R$ 100 milhões.
            </p>
          }
          <p id="dsh-goal-feedback" class="dsh-caption" aria-live="polite">
            @if (editor.feedback(); as f) {
              = {{ f.perWorkday | dshCompactMoney }} por dia útil ({{ f.workdays }} dias úteis{{ f.isEstimate ? ', estimativa sem feriados' : '' }})
              @if (f.vsLastYearPct !== null) { · {{ f.vsLastYearPct >= 0 ? '+' : '−' }}{{ absPct(f.vsLastYearPct) | dshPercent }} vs mesmo mês do ano anterior }
            } @else if (!hasInputError()) {
              Informe um valor maior que zero e até R$ 100 milhões.
            }
          </p>
        </div>
      }

      <ng-container modalFooter>
        <button type="button" class="dsh-btn" (click)="closed.emit()">Cancelar</button>
        <button type="button" class="dsh-btn is-primary" [disabled]="!editor.canSave()" (click)="editor.save()">
          {{ editor.isSaving() ? 'Salvando…' : 'Salvar meta' }}
        </button>
      </ng-container>
    </app-dsh-modal>
  `,
})
export class GoalModalComponent implements OnInit {
  protected readonly editor = inject(GoalEditorStore);

  /** Mês-alvo inicial ("YYYY-MM"). */
  readonly month = input.required<string>();
  readonly saved = output<void>();
  readonly closed = output<void>();

  private readonly goalInput = viewChild<ElementRef<HTMLInputElement>>('goalInput');
  private hasFocusedInput = false;

  /** Valor digitado e inválido (zero, negativo ou acima do limite): borda vermelha e mensagem junto ao campo. */
  protected readonly hasInputError = computed(() => this.editor.inputText().trim() !== '' && !isValidGoalValue(this.editor.parsedValue()));

  protected readonly monthText = computed(() => monthLabel(this.editor.month()));
  protected readonly references = computed(() => {
    const data = this.editor.data();
    return data ? buildReferenceRows(data) : [];
  });

  constructor() {
    effect(() => {
      if (this.editor.isSaved()) this.saved.emit();
    });
    // O campo de valor só existe depois de carregar as referências: recebe o foco uma única vez (não rouba o das setas de mês).
    effect(() => {
      const field = this.goalInput();
      if (field && !this.hasFocusedInput) {
        this.hasFocusedInput = true;
        field.nativeElement.focus();
      }
    });
  }

  ngOnInit(): void {
    this.editor.open(this.month());
  }

  protected onInput(event: Event): void {
    this.editor.setInput((event.target as HTMLInputElement).value);
  }

  protected label = suggestionLabel;
  protected isAdjustable = isAdjustableSuggestion;
  protected absPct(value: number): number {
    return Math.abs(value);
  }
}
