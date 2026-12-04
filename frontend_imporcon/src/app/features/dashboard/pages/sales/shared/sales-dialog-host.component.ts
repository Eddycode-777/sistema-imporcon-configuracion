import { Component, inject, OnDestroy } from '@angular/core';
import { ActionDialogComponent } from '../../../../../shared/components/action-dialog/action-dialog.component';
import { SalesDialogService } from './sales-dialog.service';

@Component({
  selector: 'app-sales-dialog-host',
  standalone: true,
  imports: [ActionDialogComponent],
  template: `
    @if (dialogs.dialog(); as dialog) {
      <app-action-dialog
        [title]="dialog.title"
        [message]="dialog.message"
        [type]="dialog.type"
        [confirmText]="dialog.confirmText"
        [cancelText]="dialog.cancelText"
        [loading]="dialogs.loading()"
        [inputLabel]="dialog.inputLabel || ''"
        [inputType]="dialog.inputType || 'text'"
        [inputPlaceholder]="dialog.inputPlaceholder || ''"
        [inputRequired]="dialog.inputRequired || false"
        (accepted)="dialogs.accept($event)"
        (cancelled)="dialogs.close()"
      />
    }
  `,
})
export class SalesDialogHostComponent implements OnDestroy {
  readonly dialogs = inject(SalesDialogService);

  ngOnDestroy(): void {
    this.dialogs.close(true);
  }
}
