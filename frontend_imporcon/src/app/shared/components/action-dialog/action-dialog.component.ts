import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { FormsModule } from '@angular/forms';

export type ActionDialogType = 'confirm' | 'success' | 'error';

@Component({
  selector: 'app-action-dialog',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './action-dialog.component.html',
  styleUrls: ['./action-dialog.component.scss'],
})
export class ActionDialogComponent implements OnChanges {
  @Input({ required: true }) title = '';
  @Input({ required: true }) message = '';
  @Input() type: ActionDialogType = 'confirm';
  @Input() confirmText = 'Aceptar';
  @Input() cancelText = 'Cancelar';
  @Input() loading = false;
  @Input() inputLabel = '';
  @Input() inputType: 'text' | 'number' = 'text';
  @Input() inputPlaceholder = '';
  @Input() inputRequired = false;

  @Output() accepted = new EventEmitter<string>();
  @Output() cancelled = new EventEmitter<void>();

  inputValue = '';

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['inputLabel']) this.inputValue = '';
  }

  accept(): void {
    if (this.inputRequired && !this.inputValue.trim()) return;
    this.accepted.emit(this.inputValue.trim());
  }

  get iconClass(): string {
    if (this.type === 'success') return 'bx-check';
    if (this.type === 'error') return 'bx-x';
    return 'bx-help-circle';
  }
}
