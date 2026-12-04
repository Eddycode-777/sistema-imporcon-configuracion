import { CommonModule } from '@angular/common';
import { Component, Input, OnDestroy, inject, signal } from '@angular/core';
import { CodigoPresentacion } from '../../../../core/models/catalog.models';
import { CatalogService } from '../../../../core/services/catalog.service';

@Component({
  selector: 'app-barcode-preview',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="barcode-preview" [class.compact]="compacto">
      @if (cargando()) { <span>Cargando barras…</span> }
      @else if (url()) { <img [src]="url()" [alt]="'Código ' + codigo?.valor" /> }
      @else { <span><i class="bx bx-barcode"></i>Código pendiente</span> }
    </div>
  `,
  styles: [`
    .barcode-preview { min-height: 92px; display:flex; align-items:center; justify-content:center; padding:.5rem; border:1px solid #e2e8f0; border-radius:.75rem; background:#fff; overflow:hidden; }
    .barcode-preview img { display:block; max-width:100%; height:82px; object-fit:contain; }
    .barcode-preview span { color:#64748b; font-size:.78rem; display:flex; gap:.35rem; align-items:center; }
    .barcode-preview.compact { min-height:58px; }
    .barcode-preview.compact img { height:52px; }
  `],
})
export class BarcodePreviewComponent implements OnDestroy {
  private readonly api = inject(CatalogService);
  readonly url = signal('');
  readonly cargando = signal(false);
  codigo?: CodigoPresentacion | null;
  @Input() compacto = false;

  @Input() set valorCodigo(valor: CodigoPresentacion | null | undefined) {
    this.codigo = valor;
    this.liberar();
    if (!valor?.id_codigo) return;
    this.cargando.set(true);
    this.api.vistaPreviaSvg(valor.id_codigo).subscribe({
      next: blob => { this.url.set(URL.createObjectURL(blob)); this.cargando.set(false); },
      error: () => this.cargando.set(false),
    });
  }

  ngOnDestroy(): void { this.liberar(); }
  private liberar(): void { const actual = this.url(); if (actual) URL.revokeObjectURL(actual); this.url.set(''); }
}
