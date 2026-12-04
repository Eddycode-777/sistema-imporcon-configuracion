import { CommonModule } from '@angular/common';
import { Component, HostListener, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { SupplyService } from '../../../../../core/services/supply.service';
import { TokenService } from '../../../../../core/services/token.service';
import { ActionDialogComponent } from '../../../../../shared/components/action-dialog/action-dialog.component';

type PanelRecepcion = 'conteo' | 'incidencia' | null;

@Component({
  selector: 'app-reception',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, ActionDialogComponent],
  templateUrl: './reception.component.html',
  styleUrl: './reception.component.scss',
})
export class ReceptionComponent {
  private api = inject(SupplyService);
  private route = inject(ActivatedRoute);
  private token = inject(TokenService);

  idPedido = Number(this.route.snapshot.paramMap.get('id'));
  detalle = signal<any>(null);
  cargando = signal(true);
  procesando = signal(false);
  error = signal('');
  exito = signal('');
  dialogo = signal<{titulo:string;mensaje:string;tipo:'success'|'error'}|null>(null);
  panel = signal<PanelRecepcion>(null);
  incidenciaEditando = signal<any | null>(null);
  incidenciaDetalle = signal<any | null>(null);
  incidenciaQuitar = signal<any | null>(null);
  mostrarFinalizacion = signal(false);
  rectificacionFinal = signal(false);

  esAdmin = computed(() => this.token.usuarioActual()?.nombre_rol === 'ADMINISTRADOR');
  cajas: number | null = null;
  foto: File | null = null;
  motivoRetiro = '';
  motivoRectificacion = '';
  confirmacionCierre = false;
  incidencia: any = this.formularioIncidencia();

  constructor() { this.cargar(); }

  @HostListener('document:keydown.escape')
  cerrarEmergentes(): void {
    this.incidenciaQuitar.set(null);
    this.incidenciaDetalle.set(null);
    this.mostrarFinalizacion.set(false);
  }

  cargar(): void {
    this.cargando.set(true);
    this.api.recepcionPorPedido(this.idPedido).pipe(finalize(() => this.cargando.set(false))).subscribe({
      next: r => { this.detalle.set(r); this.cajas = r.cajas_contadas; },
      error: e => this.fallo(e),
    });
  }

  abrirConteo(): void {
    this.error.set('');
    this.panel.set(this.panel() === 'conteo' ? null : 'conteo');
    this.incidenciaEditando.set(null);
  }

  guardarConteo(): void {
    if (this.cajas === null || this.cajas === undefined) {
      this.error.set('Ingresa el total de cajas contadas, incluso si es cero.');
      return;
    }
    const d = this.detalle();
    this.accion(this.api.guardarConteo(d.id_recepcion, this.cajas), 'Conteo de cajas guardado.', () => this.panel.set(null));
  }

  abrirIncidencia(registro?: any): void {
    this.error.set('');
    this.foto = null;
    this.incidenciaEditando.set(registro || null);
    this.rectificacionFinal.set(false);
    this.motivoRectificacion = '';
    this.incidencia = registro ? {
      tipo: registro.tipo,
      linea_pedido_id: registro.linea_pedido_id,
      piezas_afectadas: Number(registro.piezas_afectadas),
      piezas_recuperadas: Number(registro.piezas_recuperadas || 0),
      nota: registro.nota || '',
    } : this.formularioIncidencia();
    this.panel.set('incidencia');
  }

  cancelarIncidencia(): void {
    this.panel.set(null);
    this.incidenciaEditando.set(null);
    this.incidencia = this.formularioIncidencia();
    this.foto = null;
    this.rectificacionFinal.set(false);
    this.motivoRectificacion = '';
  }

  elegirFoto(evento: Event): void {
    this.foto = (evento.target as HTMLInputElement).files?.[0] || null;
  }

  unidadesNoUtilizables(): number {
    const afectadas = Number(this.incidencia.piezas_afectadas || 0);
    const recuperadas = this.incidencia.tipo === 'faltante' ? 0 : Number(this.incidencia.piezas_recuperadas || 0);
    return Math.max(afectadas - recuperadas, 0);
  }

  lineaSeleccionada():any|null{return (this.detalle()?.lineas_embarcadas||[]).find((linea:any)=>linea.id_linea===Number(this.incidencia.linea_pedido_id))||null;}

  perdidasRegistradas(lineaId:number,excluirId?:number):number{return this.vigentes().filter((registro:any)=>registro.linea_pedido_id===lineaId&&registro.id_incidencia!==excluirId).reduce((total:number,registro:any)=>total+Number(registro.piezas_perdidas||0),0);}

  unidadesUtilizablesRestantes():number{
    const linea=this.lineaSeleccionada();
    if(!linea)return 0;
    return Math.max(Number(linea.cantidad||0)-this.perdidasRegistradas(linea.id_linea,this.incidenciaEditando()?.id_incidencia)-this.unidadesNoUtilizables(),0);
  }

  saldoUtilizable(registro:any):number{
    const linea=(this.detalle()?.lineas_embarcadas||[]).find((actual:any)=>actual.id_linea===registro.linea_pedido_id);
    return Math.max(Number(linea?.cantidad||0)-this.perdidasRegistradas(registro.linea_pedido_id),0);
  }

  guardarIncidencia(): void {
    const afectadas = Number(this.incidencia.piezas_afectadas);
    const recuperadas = this.incidencia.tipo === 'faltante' ? 0 : Number(this.incidencia.piezas_recuperadas || 0);
    if (!this.incidencia.linea_pedido_id) return this.error.set('Selecciona el producto afectado.');
    if (!Number.isFinite(afectadas) || afectadas <= 0) return this.error.set('Ingresa una cantidad de unidades afectadas mayor que cero.');
    if (!Number.isFinite(recuperadas) || recuperadas < 0 || recuperadas > afectadas) return this.error.set('Las unidades recuperadas deben estar entre cero y las unidades afectadas.');

    const datos = {
      tipo: this.incidencia.tipo,
      linea_pedido_id: Number(this.incidencia.linea_pedido_id),
      piezas_afectadas: afectadas,
      piezas_recuperadas: recuperadas,
      nota: this.incidencia.nota || '',
    };
    const d = this.detalle();
    const editando = this.incidenciaEditando();
    if (editando) {
      if (this.rectificacionFinal()) {
        if (!this.motivoRectificacion.trim()) return this.error.set('Explica el error que se está rectificando.');
        const rectificacion = {piezas_afectadas:afectadas,piezas_recuperadas:recuperadas,nota:this.incidencia.nota||'',motivo:this.motivoRectificacion.trim()};
        this.accion(this.api.rectificarIncidencia(d.id_recepcion,editando.id_incidencia,rectificacion),'Rectificación registrada. Revise nuevamente la identificación en Catálogo antes del ingreso.',()=>this.cancelarIncidencia());
        return;
      }
      this.accion(this.api.actualizarIncidencia(d.id_recepcion, editando.id_incidencia, datos, this.foto), 'Registro de daño actualizado.', () => this.cancelarIncidencia());
      return;
    }
    this.procesando.set(true);
    this.error.set('');
    this.api.crearIncidencia(d.id_recepcion, datos, this.foto).pipe(finalize(() => this.procesando.set(false))).subscribe({
      next: () => { this.cancelarIncidencia(); this.cargar(); this.mostrarResultado('Registro guardado','El daño o faltante fue registrado correctamente.'); },
      error: e => this.fallo(e),
    });
  }

  prepararRetiro(registro: any): void {
    this.incidenciaQuitar.set(registro);
    this.motivoRetiro = '';
  }

  confirmarRetiro(): void {
    const registro = this.incidenciaQuitar();
    if (!registro) return;
    if (!this.motivoRetiro.trim()) return this.error.set('Indica brevemente por qué se quita el registro.');
    this.accion(this.api.anularIncidencia(this.detalle().id_recepcion, registro.id_incidencia, this.motivoRetiro.trim()), 'Registro incorrecto retirado.', () => this.incidenciaQuitar.set(null));
  }

  confirmarFinalizacion(): void {
    if(!this.confirmacionCierre)return this.error.set('Confirma que revisaste el conteo y las incidencias.');
    this.accion(this.api.finalizarRecepcion(this.detalle().id_recepcion), 'Recepción finalizada. Ya puede revisarse desde Catálogo.', () => this.mostrarFinalizacion.set(false));
  }

  abrirFinalizacion():void{this.confirmacionCierre=false;this.error.set('');this.mostrarFinalizacion.set(true);}
  abrirRectificacion(registro:any):void{this.abrirIncidencia(registro);this.rectificacionFinal.set(true);}

  vigentes(): any[] { return (this.detalle()?.incidencias || []).filter((i: any) => i.estado_registro === 'vigente'); }
  anuladas(): any[] { return (this.detalle()?.incidencias || []).filter((i: any) => i.estado_registro === 'anulada'); }

  estado(valor: string): string {
    return ({ pendiente: 'Pendiente', en_proceso: 'Pendiente', finalizada: 'Finalizada', danado: 'Dañado', faltante: 'Faltante', en_bodega: 'En bodega', no_entregada: 'No entregada' } as any)[valor] || valor;
  }

  resumenHistorial(evento: any): string {
    return ({
      registro_conteo: 'registró el conteo de cajas',
      correccion_conteo: 'actualizó el conteo de cajas',
      registro_incidencia: 'registró un daño o faltante',
      correccion_incidencia: 'editó un daño o faltante',
      actualizacion_resolucion_nota: 'actualizó una incidencia',
      anulacion_incidencia: 'quitó un registro incorrecto',
      finalizacion: 'finalizó la recepción',
      reapertura: 'habilitó la recepción para corrección',
    } as any)[evento.accion] || evento.accion.replaceAll('_', ' ');
  }

  private formularioIncidencia(): any {
    return { tipo: 'danado', linea_pedido_id: null, piezas_afectadas: null, piezas_recuperadas: 0, nota: '' };
  }

  private accion(observable: any, mensaje: string, despues?: () => void): void {
    this.procesando.set(true);
    this.error.set('');
    observable.pipe(finalize(() => this.procesando.set(false))).subscribe({
      next: (respuesta: any) => { this.detalle.set(respuesta); this.cajas = respuesta.cajas_contadas; despues?.(); this.mostrarResultado('Operación completada',mensaje); },
      error: (e: any) => this.fallo(e),
    });
  }

  private fallo(e: any): void {
    const mensaje=e?.error?.error||e?.error?.detail||'No se pudo completar la operación.';
    this.error.set(mensaje);
    this.mostrarResultado('No se pudo completar la acción',mensaje,'error');
  }

  private mostrarResultado(titulo:string,mensaje:string,tipo:'success'|'error'='success'):void{this.dialogo.set({titulo,mensaje,tipo});}
}
