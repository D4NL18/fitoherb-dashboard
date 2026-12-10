/**
 * Estado do modal de meta (P-185, P-188): mês-alvo, referências/sugestões, valor digitado, conflito 409 (DSH-003).
 * Isola a lógica do modal para manter o componente visual "burro". Provido pelo próprio modal (um por abertura).
 */
import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { Subscription } from 'rxjs';
import { DashboardError, GoalSuggestion, GoalSuggestionsData } from '../models/dashboard.models';
import { DashboardApiService } from '../services/dashboard-api.service';
import { toDashboardError, isGoalConflict } from '../utils/dashboard-error';
import { shiftMonth } from '../utils/dashboard-dates';
import {
  adjustSuggestion,
  buildGoalFeedback,
  formatCurrencyInput,
  isValidGoalValue,
  parseCurrencyInput,
} from '../utils/goal-editor';

export interface GoalConflict {
  currentValue: number | null;
  currentVersion: string | null;
}

@Injectable()
export class GoalEditorStore {
  private readonly api = inject(DashboardApiService);
  private readonly subscriptions: Subscription[] = [];

  constructor() {
    inject(DestroyRef).onDestroy(() => this.subscriptions.forEach((s) => s.unsubscribe()));
  }

  readonly month = signal<string>('');
  readonly isLoading = signal(false);
  readonly loadError = signal<DashboardError | null>(null);
  readonly data = signal<GoalSuggestionsData | null>(null);
  readonly suggestions = signal<GoalSuggestion[]>([]);
  readonly inputText = signal('');
  readonly currentValue = signal<number | null>(null);
  readonly version = signal<string | null>(null);
  readonly isSaving = signal(false);
  readonly saveError = signal<DashboardError | null>(null);
  readonly conflict = signal<GoalConflict | null>(null);
  readonly isSaved = signal(false);

  readonly parsedValue = computed(() => parseCurrencyInput(this.inputText()));
  readonly canSave = computed(() => isValidGoalValue(this.parsedValue()) && !this.isSaving() && !this.isLoading());
  readonly feedback = computed(() => {
    const value = this.parsedValue();
    return isValidGoalValue(value) ? buildGoalFeedback(value, this.month(), this.data()) : null;
  });

  /** Abre o editor no mês informado e carrega referências, sugestões e a meta/versão vigentes. */
  open(month: string): void {
    this.month.set(month);
    this.reset();
    this.loadMonth();
  }

  shiftMonth(delta: number): void {
    this.month.set(shiftMonth(this.month(), delta));
    this.reset();
    this.loadMonth();
  }

  setInput(text: string): void {
    this.inputText.set(text);
    this.saveError.set(null);
  }

  applySuggestion(suggestion: GoalSuggestion): void {
    this.inputText.set(formatCurrencyInput(suggestion.value));
    this.saveError.set(null);
  }

  /** ±1 p.p. no chip: recalcula localmente o valor da sugestão (sem nova chamada à API). */
  adjust(suggestionId: string, direction: 1 | -1): void {
    this.suggestions.update((list) =>
      list.map((s) => (s.id === suggestionId ? adjustSuggestion(s, direction) : s)),
    );
  }

  save(): void {
    const value = this.parsedValue();
    if (!isValidGoalValue(value) || this.isSaving()) return;
    this.isSaving.set(true);
    this.saveError.set(null);
    const expectedVersion = this.version();
    this.subscriptions.push(
      this.api.saveGoal(this.month(), { value, ...(expectedVersion ? { expectedVersion } : {}) }).subscribe({
        next: (env) => {
          this.isSaving.set(false);
          this.version.set(env.meta.version);
          this.currentValue.set(env.data.value);
          this.conflict.set(null);
          this.isSaved.set(true);
        },
        error: (err: unknown) => this.onSaveError(toDashboardError(err)),
      }),
    );
  }

  /** Conflito: usar a meta que outra pessoa gravou (descarta o valor digitado). */
  useCurrentFromConflict(): void {
    const conflict = this.conflict();
    if (!conflict) return;
    if (conflict.currentValue !== null) this.inputText.set(formatCurrencyInput(conflict.currentValue));
    this.version.set(conflict.currentVersion);
    this.conflict.set(null);
  }

  /** Conflito: sobrescrever, regravando com a versão atual no servidor. */
  overwriteFromConflict(): void {
    const conflict = this.conflict();
    if (!conflict) return;
    this.version.set(conflict.currentVersion);
    this.conflict.set(null);
    this.save();
  }

  private reset(): void {
    this.subscriptions.forEach((s) => s.unsubscribe());
    this.subscriptions.length = 0;
    this.data.set(null);
    this.suggestions.set([]);
    this.inputText.set('');
    // A versão pertence ao mês anterior: se a leitura do novo mês falhar, não pode virar `expectedVersion` (falso 409).
    this.version.set(null);
    this.currentValue.set(null);
    this.conflict.set(null);
    this.saveError.set(null);
    this.isSaved.set(false);
    this.loadError.set(null);
  }

  private loadMonth(): void {
    const month = this.month();
    this.isLoading.set(true);
    this.subscriptions.push(
      this.api.getGoalSuggestions(month).subscribe({
        next: (env) => {
          this.data.set(env.data);
          this.suggestions.set(env.data.suggestions);
          this.isLoading.set(false);
          this.loadCurrentGoal(month);
        },
        error: (err: unknown) => {
          this.isLoading.set(false);
          this.loadError.set(toDashboardError(err));
        },
      }),
    );
  }

  private loadCurrentGoal(month: string): void {
    this.subscriptions.push(
      this.api.getGoals(Number(month.slice(0, 4))).subscribe({
        next: (env) => {
          const found = env.data.items.find((g) => g.month === month) ?? null;
          this.currentValue.set(found?.value ?? null);
          this.version.set(env.meta.version ?? null);
          if (found && !this.inputText()) this.inputText.set(formatCurrencyInput(found.value));
        },
        error: () => this.currentValue.set(null),
      }),
    );
  }

  private onSaveError(error: DashboardError): void {
    this.isSaving.set(false);
    if (!isGoalConflict(error)) {
      this.saveError.set(error);
      return;
    }
    // 409: busca a meta/versão vigentes para o usuário decidir entre "usar a nova" ou "sobrescrever".
    const month = this.month();
    this.subscriptions.push(
      this.api.getGoals(Number(month.slice(0, 4))).subscribe({
        next: (env) =>
          this.conflict.set({
            currentValue: env.data.items.find((g) => g.month === month)?.value ?? null,
            currentVersion: env.meta.version ?? null,
          }),
        error: () => this.conflict.set({ currentValue: null, currentVersion: null }),
      }),
    );
  }
}
