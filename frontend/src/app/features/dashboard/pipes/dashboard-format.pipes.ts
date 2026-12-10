/**
 * Pipes pt-BR do Dashboard de Vendas: encapsulam os formatadores puros para uso direto nos templates.
 */
import { Pipe, PipeTransform } from '@angular/core';
import {
  formatCompactMoney,
  formatHours,
  formatInteger,
  formatMoney,
  formatOneDecimal,
  formatPercent,
  formatPercentPoints,
  formatPerHour,
  formatSignedCompactMoney,
} from '../utils/dashboard-format';

type Maybe = number | null | undefined;

@Pipe({ name: 'dshMoney', standalone: true })
export class DshMoneyPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatMoney(value);
  }
}

@Pipe({ name: 'dshCompactMoney', standalone: true })
export class DshCompactMoneyPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatCompactMoney(value);
  }
}

@Pipe({ name: 'dshSignedMoney', standalone: true })
export class DshSignedMoneyPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatSignedCompactMoney(value);
  }
}

@Pipe({ name: 'dshPercent', standalone: true })
export class DshPercentPipe implements PipeTransform {
  transform(value: Maybe, decimals = 1): string {
    return formatPercent(value, decimals);
  }
}

@Pipe({ name: 'dshPp', standalone: true })
export class DshPpPipe implements PipeTransform {
  transform(value: Maybe, decimals = 1): string {
    return formatPercentPoints(value, decimals);
  }
}

@Pipe({ name: 'dshInt', standalone: true })
export class DshIntPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatInteger(value);
  }
}

@Pipe({ name: 'dshDecimal', standalone: true })
export class DshDecimalPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatOneDecimal(value);
  }
}

@Pipe({ name: 'dshHours', standalone: true })
export class DshHoursPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatHours(value);
  }
}

@Pipe({ name: 'dshPerHour', standalone: true })
export class DshPerHourPipe implements PipeTransform {
  transform(value: Maybe): string {
    return formatPerHour(value);
  }
}
