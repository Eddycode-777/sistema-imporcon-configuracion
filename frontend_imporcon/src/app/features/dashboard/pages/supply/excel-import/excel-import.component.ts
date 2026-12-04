import { CommonModule } from '@angular/common';
import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { SupplyService } from '../../../../../core/services/supply.service';
import { ActionDialogComponent } from '../../../../../shared/components/action-dialog/action-dialog.component';

interface FilaExcel {
  id_staging: number;
  pestana_origen: string;
  numero_fila_origen: number;
  tipo_fuente: string;
  codigo_item_excel: string;
  descripcion: string | null;
  cantidad: string | null;
  unidad_texto: string | null;
  cartones: string | null;
  cbm_total: string | null;
  precio_fob_usd: string | null;
  precio_unitario_rmb: string | null;
  proveedor_texto: string | null;
  estado_cumplimiento: string | null;
  detalle_temporal: string | null;
}

interface GrupoConciliacion {
  clave: string;
  filas: FilaExcel[];
  codigo: string;
  descripcion: string;
  cantidad: string | null;
  unidad: string;
  precioRmb: string | null;
  precioFob: string | null;
  proveedor: string | null;
  estado: string;
}

interface DecisionGrupo {
  decision: '' | 'conciliada' | 'no_conciliada';
}

@Component({
  selector: 'app-excel-import',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, ActionDialogComponent],
  templateUrl: './excel-import.component.html',
  styleUrls: ['./excel-import.component.scss', './excel-import-manual.scss', './excel-import-confirmation.scss'],
})
export class ExcelImportComponent {
  readonly maximoExcelBytes = 20 * 1024 * 1024;
  private readonly api = inject(SupplyService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);

  readonly id = Number(this.route.snapshot.paramMap.get('id'));
  readonly paso = signal(1);
  readonly cargando = signal(false);
  readonly error = signal('');
  readonly dialogo = signal<{title:string;message:string;type:'confirm'|'success'|'error';confirmText:string}|null>(null);
  private navegarAlCerrar = false;
  readonly analisis = signal<any>(null);
  readonly sesion = signal<any>(null);
  readonly tamanoPagina = 10;
  readonly paginaActual = signal(1);
  readonly grupos = computed<GrupoConciliacion[]>(() => this.agruparFilas(this.sesion()?.filas || []));
  readonly totalPaginas = computed(() =>
    Math.max(1, Math.ceil(this.grupos().length / this.tamanoPagina)),
  );
  readonly gruposPagina = computed(() => {
    const inicio = (this.paginaActual() - 1) * this.tamanoPagina;
    return this.grupos().slice(inicio, inicio + this.tamanoPagina);
  });

  archivo: File | null = null;
  encabezado: any = {
    codigo_contenedor: '',
    numero_sello: '',
    tipo_contenedor: '',
    buque: '',
    puerto_origen: '',
    puerto_destino: '',
    numero_invoice: '',
    fecha_partida: '',
    fecha_estimada_llegada: '',
  };
  decisionesPestanas: Record<string, any> = {};
  decisionesGrupos: Record<string, DecisionGrupo> = {};
  elegir(event: Event): void {
    const input = event.target as HTMLInputElement;
    const archivo = input.files?.[0] || null;
    if (archivo && archivo.size > this.maximoExcelBytes) {
      this.archivo = null;
      input.value = '';
      this.analisis.set(null);
      this.error.set('El archivo Excel supera el tamaño máximo permitido de 20 MB.');
      return;
    }
    this.archivo = archivo;
    this.analisis.set(null);
    this.error.set('');
  }

  analizar(): void {
    if (!this.archivo) return this.error.set('Selecciona un archivo .xlsx.');
    this.trabajar(this.api.analizarExcel(this.id, this.archivo), (r: any) => {
      this.analisis.set(r);
      Object.assign(this.encabezado, r.encabezado_sugerido || {});
      for (const p of r.pestanas) {
        this.decisionesPestanas[p.nombre] = {
          incluir: !!p.tipo_sugerido,
          tipo: p.tipo_sugerido || '',
          estado: p.estado_sugerido || '',
        };
      }
      this.paso.set(2);
    });
  }

  preparar(): void {
    if (!this.archivo) return;
    const sinTipo = Object.entries(this.decisionesPestanas).some(([, d]) => d.incluir && !d.tipo);
    if (sinTipo) return this.error.set('Asigna un tipo a cada pestaña incluida.');
    this.trabajar(
      this.api.prepararExcel(this.id, this.archivo, this.decisionesPestanas, this.encabezado),
      (r: any) => {
        this.sesion.set(r);
        this.decisionesGrupos = {};
        for (const grupo of this.grupos()) {
          this.decisionesGrupos[grupo.clave] = {
            decision: '',
          };
        }
        this.paginaActual.set(1);
        this.paso.set(3);
      },
    );
  }

  conciliar(): void {
    const incompleta = this.grupos().some(grupo => {
      const decision = this.decisionesGrupos[grupo.clave];
      return !decision?.decision;
    });
    if (incompleta) return this.error.set('Resuelve todos los detalles antes de continuar.');

    const decisiones = this.grupos().flatMap(grupo => {
      const decision = this.decisionesGrupos[grupo.clave];
      return grupo.filas.map(fila => ({
        id_staging: fila.id_staging,
        decision: decision.decision,
        detalle_temporal: grupo.clave,
        incluir: true,
      }));
    });
    this.trabajar(
      this.api.conciliarExcel(this.sesion().sesion_importacion_id, decisiones),
      (r: any) => {
        this.sesion.set(r);
        this.paso.set(4);
      },
    );
  }

  irAPagina(pagina: number): void {
    if (pagina >= 1 && pagina <= this.totalPaginas()) this.paginaActual.set(pagina);
  }

  hastaDetalleActual(): number {
    return Math.min(this.paginaActual() * this.tamanoPagina, this.grupos().length);
  }

  pestanasIdentificadas(): any[] {
    return (this.analisis()?.pestanas || []).filter((p: any) => !!p.tipo_sugerido);
  }

  nombreTipoPestana(tipo: string): string {
    return ({
      packing_list: 'Packing list',
      invoice: 'Invoice',
      cotizacion_interna: 'Cotización interna RMB',
      estado: 'Estado de mercadería',
    } as Record<string, string>)[tipo] || 'Tipo pendiente de elegir';
  }

  confirmar(): void {
    this.dialogo.set({title:'Confirmar pedido',message:'Se aplicarán los datos finales enviados por el agente y el pedido pasará a confirmado. ¿Deseas continuar?',type:'confirm',confirmText:'Confirmar pedido'});
  }

  aceptarDialogo():void{
    const dialogo=this.dialogo();
    if(!dialogo)return;
    if(dialogo.type==='confirm'){
      this.dialogo.set(null);
      this.trabajar(this.api.confirmarExcel(this.sesion().sesion_importacion_id),()=>{
        this.navegarAlCerrar=true;
        this.dialogo.set({title:'Pedido confirmado',message:'Los datos finales del agente fueron aplicados correctamente y el pedido quedó confirmado.',type:'success',confirmText:'Aceptar'});
      });
      return;
    }
    this.cerrarDialogo();
  }

  cerrarDialogo():void{
    this.dialogo.set(null);
    if(this.navegarAlCerrar){this.navegarAlCerrar=false;this.router.navigate(['/dashboard/importaciones/pedidos',this.id]);}
  }

  imprimirListaFormal(): void {
    this.api.exportarResumenVigentePdf(this.id).subscribe({
      next: archivo => {
        const url = URL.createObjectURL(archivo);
        const enlace = document.createElement('a');
        enlace.href = url;
        enlace.download = `lista_formal_pedido_${this.id}.pdf`;
        enlace.click();
        URL.revokeObjectURL(url);
      },
      error: e => this.fallo(e),
    });
  }

  nombreEstado(estado: string): string {
    return ({
      embarcada: 'Embarcada',
      en_bodega: 'En bodega',
      no_entregada: 'No entregada',
    } as Record<string, string>)[estado] || 'Sin destino detectado';
  }

  nombreFuente(tipo: string): string {
    return ({
      packing_list: 'Packing List',
      invoice: 'Invoice',
      cotizacion_interna: 'Cotización RMB',
      estado: 'Estado de mercadería',
    } as Record<string, string>)[tipo] || tipo;
  }

  private agruparFilas(filas: FilaExcel[]): GrupoConciliacion[] {
    const agrupadas = new Map<string, FilaExcel[]>();
    for (const fila of filas) {
      const clave = fila.detalle_temporal || `fila-${fila.id_staging}`;
      agrupadas.set(clave, [...(agrupadas.get(clave) || []), fila]);
    }
    return [...agrupadas.entries()].map(([clave, fuentes]) => ({
      clave,
      filas: fuentes,
      codigo: this.primero(fuentes, 'codigo_item_excel') || 'Sin código',
      descripcion: this.primero(fuentes, 'descripcion') || 'Sin descripción',
      cantidad: this.primero(fuentes, 'cantidad'),
      unidad: this.primero(fuentes, 'unidad_texto') || '',
      precioRmb: this.primero(fuentes, 'precio_unitario_rmb'),
      precioFob: this.primero(fuentes, 'precio_fob_usd'),
      proveedor: this.primero(fuentes, 'proveedor_texto'),
      estado: this.primero(fuentes, 'estado_cumplimiento') || '',
    }));
  }

  private primero(filas: FilaExcel[], campo: keyof FilaExcel): string | null {
    const valor = filas.map(fila => fila[campo]).find(item => item !== null && item !== '');
    return valor === undefined || valor === null ? null : String(valor);
  }

  private trabajar(obs: any, listo: (r: any) => void): void {
    this.cargando.set(true);
    this.error.set('');
    obs.pipe(finalize(() => this.cargando.set(false))).subscribe({
      next: listo,
      error: (e: any) => this.fallo(e),
    });
  }

  private fallo(e: any): void {
    const mensaje=e?.error?.detail||e?.error?.error||'No se pudo completar la operación.';
    this.error.set(mensaje);
    this.dialogo.set({title:'No se pudo completar la acción',message:mensaje,type:'error',confirmText:'Aceptar'});
  }
}
