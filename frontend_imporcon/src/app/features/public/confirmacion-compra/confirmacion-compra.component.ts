import { CommonModule } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { finalize } from 'rxjs';
import { ConfirmacionCotizacion } from '../../../core/models/supply.models';
import { SupplyService } from '../../../core/services/supply.service';

@Component({
  selector: 'app-confirmacion-compra',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './confirmacion-compra.component.html',
  styleUrl: './confirmacion-compra.component.scss',
})
export class ConfirmacionCompraComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly api = inject(SupplyService);
  readonly cargando = signal(true);
  readonly error = signal('');
  readonly confirmacion = signal<ConfirmacionCotizacion | null>(null);

  ngOnInit(): void {
    const token = this.route.snapshot.paramMap.get('token') ?? '';
    this.api.abrirConfirmacion(token).pipe(finalize(() => this.cargando.set(false))).subscribe({
      next: c => this.confirmacion.set(c),
      error: e => this.error.set(e?.error?.error || 'El enlace venció o no es válido.'),
    });
  }
}
