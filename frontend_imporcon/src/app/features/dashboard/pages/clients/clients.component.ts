import { CommonModule } from '@angular/common';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize, Observable } from 'rxjs';

import {
  Cliente,
  ClientePayload,
  ConfiguracionDescuentosClientes,
  DetalleCliente,
  MetricasClientes,
} from '../../../../core/models/client.models';
import { ClientService } from '../../../../core/services/client.service';
import { ActionDialogComponent, ActionDialogType } from '../../../../shared/components/action-dialog/action-dialog.component';

type PanelCliente = 'formulario' | 'detalle' | 'credito' | 'limites' | 'estado' | 'descuentos' | null;
interface DialogoCliente { title:string; message:string; type:ActionDialogType; confirmText:string; cancelText:string; }

const formularioVacio = (): ClientePayload => ({
  nombre_completo: '',
  nombre_negocio: '',
  ci: '',
  telefono: '',
  correo: '',
  referencia_nombre: '',
  referencia_telefono: '',
  referencia_relacion: '',
  clasificacion: 'nuevo',
  observaciones: '',
});

@Component({
  selector: 'app-clients',
  standalone: true,
  imports: [CommonModule, FormsModule, ActionDialogComponent],
  templateUrl: './clients.component.html',
  styleUrl: './clients.component.scss',
})
export class ClientsComponent implements OnInit {
  private readonly api = inject(ClientService);
  private readonly destroyRef = inject(DestroyRef);

  readonly clientes = signal<Cliente[]>([]);
  readonly detalle = signal<DetalleCliente | null>(null);
  readonly panel = signal<PanelCliente>(null);
  readonly cargando = signal(false);
  readonly guardando = signal(false);
  readonly dialogo = signal<DialogoCliente | null>(null);
  readonly procesandoDialogo = signal(false);
  readonly coincidencias = signal<Cliente[]>([]);
  readonly metricas = signal<MetricasClientes>({ activos: 0, fijos: 0, credito_habilitado: 0 });
  readonly total = signal(0);
  readonly pagina = signal(1);
  readonly totalPaginas = signal(1);

  busqueda = '';
  clasificacion = '';
  estadoCredito = '';
  estado = 'activos';
  editandoId: number | null = null;
  formulario = formularioVacio();
  coincidenciasRevisadas = false;
  accionMotivo = '';
  accionCredito: 'habilitado' | 'suspendido' = 'habilitado';
  accionActivo = true;
  limiteCreditosActivos = 2;
  limiteCreditoBs = 5000;
  limiteMotivo = '';
  descuentos: ConfiguracionDescuentosClientes | null = null;
  descuentoNuevo = 10;
  descuentoFijo = 20;
  private accionPendiente: (() => void) | null = null;

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    this.cargando.set(true);
    this.api.listar({
      q: this.busqueda,
      clasificacion: this.clasificacion,
      estado_credito: this.estadoCredito,
      estado: this.estado,
      pagina: this.pagina(),
    }).pipe(
      finalize(() => this.cargando.set(false)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (respuesta) => {
        this.clientes.set(respuesta.resultados);
        this.total.set(respuesta.total);
        this.totalPaginas.set(respuesta.total_paginas);
        this.metricas.set(respuesta.metricas);
      },
      error: (e) => this.mostrarError(e),
    });
  }

  buscar(): void {
    this.pagina.set(1);
    this.cargar();
  }

  limpiarFiltros(): void {
    this.busqueda = '';
    this.clasificacion = '';
    this.estadoCredito = '';
    this.estado = 'activos';
    this.buscar();
  }

  hayFiltros(): boolean {
    return Boolean(this.busqueda || this.clasificacion || this.estadoCredito || this.estado !== 'activos');
  }

  irPagina(pagina: number): void {
    if (pagina < 1 || pagina > this.totalPaginas()) return;
    this.pagina.set(pagina);
    this.cargar();
  }

  abrirNuevo(): void {
    this.editandoId = null;
    this.formulario = formularioVacio();
    this.coincidencias.set([]);
    this.coincidenciasRevisadas = false;
    this.panel.set('formulario');
  }

  abrirEdicion(cliente: Cliente | DetalleCliente): void {
    this.editandoId = cliente.id_cliente;
    this.formulario = {
      nombre_completo: cliente.nombre_completo,
      nombre_negocio: cliente.nombre_negocio,
      ci: cliente.ci,
      telefono: cliente.telefono,
      correo: cliente.correo,
      referencia_nombre: cliente.referencia_nombre,
      referencia_telefono: cliente.referencia_telefono,
      referencia_relacion: cliente.referencia_relacion,
      clasificacion: cliente.clasificacion,
      observaciones: cliente.observaciones,
    };
    this.coincidencias.set([]);
    this.coincidenciasRevisadas = true;
    this.panel.set('formulario');
  }

  guardarCliente(): void {
    if (!this.formulario.nombre_completo.trim()) {
      this.mostrarError('El nombre completo es obligatorio.');
      return;
    }
    if (!this.editandoId && !this.coincidenciasRevisadas) {
      this.verificarCoincidencias(true);
      return;
    }
    this.persistirCliente();
  }

  verificarCoincidencias(guardarSiNoHay = false): void {
    const consulta = (this.formulario.ci || this.formulario.telefono || this.formulario.nombre_completo).trim();
    if (consulta.length < 2) {
      this.coincidenciasRevisadas = true;
      if (guardarSiNoHay) this.persistirCliente();
      return;
    }
    this.guardando.set(true);
    this.api.coincidencias(consulta).pipe(
      finalize(() => this.guardando.set(false)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (respuesta) => {
        this.coincidencias.set(respuesta.coincidencias);
        this.coincidenciasRevisadas = true;
        if (!respuesta.coincidencias.length && guardarSiNoHay) this.persistirCliente();
      },
      error: (e) => this.mostrarError(e),
    });
  }

  crearDeTodosModos(): void {
    this.coincidenciasRevisadas = true;
    this.persistirCliente();
  }

  private persistirCliente(): void {
    const editandoId = this.editandoId;
    const peticion = editandoId
      ? this.api.actualizar(editandoId, this.formulario)
      : this.api.crear(this.formulario);
    this.pedirConfirmacion(
      editandoId ? 'Guardar cambios' : 'Crear cliente',
      editandoId
        ? `¿Estás seguro de actualizar los datos de “${this.formulario.nombre_completo.trim()}”?`
        : `¿Estás seguro de crear la ficha de “${this.formulario.nombre_completo.trim()}”? Se registrará con crédito suspendido.`,
      editandoId ? 'Guardar cambios' : 'Crear cliente',
      () => this.ejecutarPeticion(peticion, editandoId ? 'Los datos del cliente fueron actualizados correctamente.' : 'El cliente fue registrado correctamente.', (cliente) => {
        this.panel.set(null);
        this.cargar();
        if (editandoId) this.abrirDetalle(cliente.id_cliente);
      }),
    );
  }

  abrirDetalle(id: number): void {
    this.api.detalle(id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (cliente) => {
        this.detalle.set(cliente);
        this.panel.set('detalle');
      },
      error: (e) => this.mostrarError(e),
    });
  }

  prepararCredito(cliente: DetalleCliente): void {
    this.accionCredito = cliente.estado_credito === 'habilitado' ? 'suspendido' : 'habilitado';
    this.accionMotivo = '';
    this.panel.set('credito');
  }

  prepararEstado(cliente: DetalleCliente): void {
    this.accionActivo = !cliente.activo;
    this.accionMotivo = '';
    this.panel.set('estado');
  }

  prepararLimites(cliente: DetalleCliente): void {
    this.limiteCreditosActivos = cliente.limite_creditos_activos;
    this.limiteCreditoBs = Number(cliente.limite_credito_bs);
    this.limiteMotivo = '';
    this.panel.set('limites');
  }

  confirmarLimites(): void {
    const cliente = this.detalle();
    if (!cliente) return;
    if (!Number.isInteger(Number(this.limiteCreditosActivos)) || Number(this.limiteCreditosActivos) < 1 || Number(this.limiteCreditosActivos) > 100) {
      this.mostrarError('El máximo de créditos activos debe estar entre 1 y 100.');
      return;
    }
    if (Number(this.limiteCreditoBs) <= 0 || Number(this.limiteCreditoBs) > 10000) {
      this.mostrarError('El límite total de deuda debe estar entre Bs 0,01 y Bs 10.000.');
      return;
    }
    if (this.limiteMotivo.trim().length < 3) {
      this.mostrarError('Explique el motivo de la modificación de límites.');
      return;
    }
    this.pedirConfirmacion('Modificar límites de crédito', `¿Estás seguro de establecer ${this.limiteCreditosActivos} créditos activos y Bs ${Number(this.limiteCreditoBs).toFixed(2)} como límite de deuda?`, 'Guardar límites', () => this.ejecutarAccion(
      this.api.actualizarLimitesCredito(cliente.id_cliente, {
        limite_creditos_activos: Number(this.limiteCreditosActivos),
        limite_credito_bs: Number(this.limiteCreditoBs),
        motivo: this.limiteMotivo.trim(),
      }),
      'Límites de crédito actualizados.', cliente.id_cliente,
    ));
  }

  confirmarCredito(): void {
    const cliente = this.detalle();
    if (!cliente || this.accionMotivo.trim().length < 3) {
      this.mostrarError('Explique el motivo del cambio de crédito.');
      return;
    }
    this.pedirConfirmacion(this.accionCredito==='habilitado'?'Habilitar crédito':'Suspender crédito',`¿Estás seguro de ${this.accionCredito==='habilitado'?'habilitar':'suspender'} el crédito de “${cliente.nombre_completo}”?`,'Confirmar cambio',()=>this.ejecutarAccion(
      this.api.cambiarCredito(cliente.id_cliente, this.accionCredito, this.accionMotivo),
      this.accionCredito==='habilitado'?'El crédito fue habilitado correctamente.':'El crédito fue suspendido correctamente.', cliente.id_cliente,
    ));
  }

  confirmarEstado(): void {
    const cliente = this.detalle();
    if (!cliente || this.accionMotivo.trim().length < 3) {
      this.mostrarError('Explique el motivo del cambio de estado.');
      return;
    }
    this.pedirConfirmacion(this.accionActivo?'Reactivar cliente':'Desactivar cliente',`¿Estás seguro de ${this.accionActivo?'reactivar':'desactivar'} a “${cliente.nombre_completo}”?`,'Confirmar cambio',()=>this.ejecutarAccion(
      this.api.cambiarEstado(cliente.id_cliente, this.accionActivo, this.accionMotivo),
      this.accionActivo ? 'El cliente fue reactivado correctamente.' : 'El cliente fue desactivado correctamente.', cliente.id_cliente,
    ));
  }

  private ejecutarAccion(peticion: ReturnType<ClientService['cambiarEstado']>, mensaje: string, clienteId: number): void {
    this.ejecutarPeticion(peticion,mensaje,()=>{this.cargar();this.abrirDetalle(clienteId);});
  }

  abrirDescuentos(): void {
    this.api.descuentos().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (configuracion) => {
        this.descuentos = configuracion;
        this.descuentoNuevo = Number(configuracion.nuevo);
        this.descuentoFijo = Number(configuracion.fijo);
        this.panel.set('descuentos');
      },
      error: (e) => this.mostrarError(e),
    });
  }

  guardarDescuentos(): void {
    if (!this.descuentos) return;
    const peticion=this.api.actualizarDescuentos({
      nuevo: this.descuentoNuevo,
      fijo: this.descuentoFijo,
      version: this.descuentos.version,
    });
    this.pedirConfirmacion('Guardar descuentos habituales',`¿Estás seguro de establecer ${this.descuentoNuevo}% para clientes nuevos y ${this.descuentoFijo}% para clientes fijos?`,'Guardar porcentajes',()=>this.ejecutarPeticion(peticion,'Los descuentos habituales fueron actualizados correctamente.',(configuracion)=>{
        this.descuentos = configuracion;
        this.panel.set(null);
      }));
  }

  volverDetalle(): void {
    this.panel.set(this.detalle() ? 'detalle' : null);
  }

  cerrarPanel(): void {
    this.panel.set(null);
    this.detalle.set(null);
  }

  rangoInicio(): number {
    return this.total() ? (this.pagina() - 1) * 12 + 1 : 0;
  }

  rangoFin(): number {
    return Math.min(this.pagina() * 12, this.total());
  }

  iniciales(nombre: string): string {
    return nombre.split(' ').filter(Boolean).slice(0, 2).map((parte) => parte[0]).join('').toUpperCase();
  }

  private pedirConfirmacion(title:string,message:string,confirmText:string,accion:()=>void):void{
    this.accionPendiente=accion;
    this.procesandoDialogo.set(false);
    this.dialogo.set({title,message,type:'confirm',confirmText,cancelText:'Cancelar'});
  }
  private ejecutarPeticion<T>(peticion:Observable<T>,mensaje:string,listo:(respuesta:T)=>void):void{
    this.guardando.set(true);this.procesandoDialogo.set(true);
    peticion.pipe(finalize(()=>this.guardando.set(false)),takeUntilDestroyed(this.destroyRef)).subscribe({
      next:(respuesta)=>{listo(respuesta);this.mostrarResultado('Operación completada',mensaje);},
      error:(e)=>this.mostrarError(e),
    });
  }
  aceptarDialogo():void{if(this.dialogo()?.type==='confirm'&&this.accionPendiente){this.accionPendiente();return;}this.cerrarDialogo();}
  cerrarDialogo():void{if(this.procesandoDialogo())return;this.dialogo.set(null);this.accionPendiente=null;}
  private mostrarResultado(title:string,message:string,type:ActionDialogType='success'):void{
    this.accionPendiente=null;this.procesandoDialogo.set(false);
    this.dialogo.set({title,message,type,confirmText:'Aceptar',cancelText:'Cancelar'});
  }
  private mostrarError(error: any): void {
    const mensaje=typeof error==='string'?error:(error?.error?.error || this.extraerError(error?.error) || 'No se pudo completar la operación.');
    this.mostrarResultado('No se pudo completar la acción',mensaje,'error');
  }

  private extraerError(valor: any): string {
    if (!valor || typeof valor !== 'object') return '';
    const primero = Object.values(valor)[0];
    return Array.isArray(primero) ? String(primero[0]) : String(primero ?? '');
  }

}
