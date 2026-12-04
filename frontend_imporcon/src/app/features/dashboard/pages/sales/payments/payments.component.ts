import {CommonModule} from '@angular/common';
import {Component,inject,OnInit,signal} from '@angular/core';
import {FormsModule} from '@angular/forms';
import {RouterLink} from '@angular/router';
import {forkJoin} from 'rxjs';
import {ClienteVentaOpcion,CuotaPlanPago,DeudaCliente,OpcionesVentas,Pago,RegistrarPagoPayload,SaldoVenta} from '../../../../../core/models/sales.models';
import {SalesService} from '../../../../../core/services/sales.service';
import {SalesDialogHostComponent} from '../shared/sales-dialog-host.component';
import {SalesDialogService} from '../shared/sales-dialog.service';

type SeleccionCobro={ventaId:number;ventaCodigo:string;cuotaId:number|null;cuotaNumero:number|null;descripcion:string;saldo:number};

@Component({selector:'app-payments',standalone:true,imports:[CommonModule,FormsModule,RouterLink,SalesDialogHostComponent],templateUrl:'./payments.component.html',styleUrl:'./payments.component.scss'})
export class PaymentsComponent implements OnInit{
  private readonly service=inject(SalesService);private readonly dialogs=inject(SalesDialogService);
  readonly opciones=signal<OpcionesVentas|null>(null);readonly deuda=signal<DeudaCliente|null>(null);readonly pagos=signal<Pago[]>([]);readonly seleccion=signal<SeleccionCobro|null>(null);
  clienteId:number|null=null;busqueda='';monto=0;medio:'efectivo'|'transferencia'|'qr'|'otro'='efectivo';recibido=0;referencia='';observacion='';

  ngOnInit(){forkJoin({o:this.service.opcionesVentas(),p:this.service.pagos()}).subscribe({next:r=>{this.opciones.set(r.o);this.pagos.set(r.p.resultados);},error:e=>this.mostrarError(e)});}
  clientesConDeuda(){return (this.opciones()?.clientes||[]).filter(c=>Number(c.deuda_total)>0);}
  clientesFiltrados(){const q=this.busqueda.trim().toLocaleLowerCase();return this.clientesConDeuda().filter(c=>!q||c.nombre_completo.toLocaleLowerCase().includes(q)||(c.ci||'').toLocaleLowerCase().includes(q)).slice(0,8);}
  elegirCliente(cliente:ClienteVentaOpcion){this.clienteId=cliente.id_cliente;this.busqueda=`${cliente.nombre_completo} · ${cliente.ci||'Sin documento'}`;this.cargarCliente();}
  cambiarCliente(){this.clienteId=null;this.busqueda='';this.deuda.set(null);this.limpiarSeleccion();this.service.pagos().subscribe({next:r=>this.pagos.set(r.resultados),error:e=>this.mostrarError(e)});}
  cargarCliente(){this.deuda.set(null);this.limpiarSeleccion();if(!this.clienteId){this.service.pagos().subscribe({next:r=>this.pagos.set(r.resultados),error:e=>this.mostrarError(e)});return;}forkJoin({d:this.service.deuda(this.clienteId),p:this.service.pagos(this.clienteId)}).subscribe({next:r=>{this.deuda.set(r.d);this.pagos.set(r.p.resultados);},error:e=>this.mostrarError(e)});}
  seleccionarVenta(venta:SaldoVenta){this.establecerSeleccion({ventaId:venta.id_venta,ventaCodigo:venta.codigo,cuotaId:null,cuotaNumero:null,descripcion:`${venta.codigo} · deuda sin plan`,saldo:Number(venta.saldo)});}
  seleccionarCuota(venta:SaldoVenta,cuota:CuotaPlanPago){if(Number(cuota.saldo)<=0)return;this.establecerSeleccion({ventaId:venta.id_venta,ventaCodigo:venta.codigo,cuotaId:cuota.id_cuota,cuotaNumero:cuota.numero,descripcion:`${venta.codigo} · Cuota #${cuota.numero}`,saldo:Number(cuota.saldo)});}
  private establecerSeleccion(seleccion:SeleccionCobro){this.seleccion.set(seleccion);this.monto=seleccion.saldo;this.recibido=0;this.referencia='';this.observacion='';}
  limpiarSeleccion(){this.seleccion.set(null);this.monto=0;this.recibido=0;this.referencia='';this.observacion='';}
  deudaTotal(){return Number(this.deuda()?.deuda_total)||0;}
  deudaVencida(){return (this.deuda()?.ventas||[]).reduce((total,v)=>total+(v.plan_pago?.cuotas||[]).filter(c=>c.estado==='vencida').reduce((s,c)=>s+Number(c.saldo),0),0);}
  proximoVencimiento(){const cuotas=(this.deuda()?.ventas||[]).flatMap(v=>v.plan_pago?.cuotas||[]).filter(c=>Number(c.saldo)>0).sort((a,b)=>a.fecha_vencimiento.localeCompare(b.fecha_vencimiento));return cuotas[0]||null;}
  cambio(){return this.medio==='efectivo'&&this.recibido>this.monto?this.recibido-this.monto:0;}
  tienePendienteAnterior(venta:SaldoVenta,cuota:CuotaPlanPago){return !!venta.plan_pago?.cuotas.some(c=>c.numero<cuota.numero&&Number(c.saldo)>0);}
  etiquetaCuota(estado:string){return({pendiente:'Pendiente',parcial:'Pago parcial',vencida:'Vencida',pagada:'Pagada'} as Record<string,string>)[estado]||estado;}
  destinoPago(pago:Pago){if(pago.cuotas?.length)return pago.cuotas.map(c=>`${c.venta_codigo} · Cuota #${c.numero}`).join(', ');return pago.aplicaciones.map(a=>a.venta_codigo).join(', ')||'—';}
  registrar(){const s=this.seleccion();if(!this.clienteId||!s){this.dialogs.error(null,'Seleccione una venta o cuota pendiente.');return;}if(this.monto<=0||this.monto>s.saldo){this.dialogs.error(null,`El monto debe ser mayor a cero y no superar Bs ${s.saldo.toFixed(2)}.`);return;}const recibido=this.medio==='efectivo'?this.recibido:this.monto;if(recibido<this.monto){this.dialogs.error(null,'El dinero recibido no puede ser menor que el monto a pagar.');return;}const payload:RegistrarPagoPayload={cliente_id:this.clienteId,tipo:'abono',medios:[{medio:this.medio,monto_aplicado:this.monto,monto_recibido:recibido,referencia:this.referencia}],aplicaciones:[{venta_id:s.ventaId,cuota_id:s.cuotaId,monto_aplicado:this.monto}],observacion:this.observacion,clave_idempotencia:crypto.randomUUID()};this.dialogs.confirm({title:'Registrar pago',message:`Se registrará un pago de Bs ${this.monto.toFixed(2)} para ${s.descripcion}. ¿Deseas continuar?`,confirmText:'Registrar pago',request:()=>this.service.registrarPago(payload),successMessage:p=>`${p.codigo} fue registrado correctamente.`,onSuccess:p=>{this.limpiarSeleccion();this.refrescarDespuesDelCobro(Number(p.deuda_nueva));},errorMessage:'No fue posible registrar el pago.'});}
  private refrescarDespuesDelCobro(deudaNueva:number){this.service.opcionesVentas().subscribe({next:o=>this.opciones.set(o),error:e=>this.mostrarError(e)});if(deudaNueva<=0){this.clienteId=null;this.busqueda='';this.deuda.set(null);this.service.pagos().subscribe({next:r=>this.pagos.set(r.resultados),error:e=>this.mostrarError(e)});}else this.cargarCliente();}
  imprimir(id:number){this.service.documentoPago(id).subscribe({next:b=>{const u=URL.createObjectURL(b);window.open(u,'_blank');setTimeout(()=>URL.revokeObjectURL(u),60000);},error:e=>this.mostrarError(e)});}
  anular(p:Pago){this.dialogs.confirm({title:'Anular pago',message:`El pago ${p.codigo} será anulado, pero permanecerá visible en el historial.`,confirmText:'Anular pago',inputLabel:'Motivo de anulación',inputPlaceholder:'Explique por qué se anula el pago',inputRequired:true,request:motivo=>this.service.anularPago(p.id_pago,motivo),successMessage:'El pago fue anulado correctamente y se conservó su historial.',onSuccess:()=>{this.service.opcionesVentas().subscribe({next:o=>this.opciones.set(o),error:e=>this.mostrarError(e)});this.cargarCliente();},errorMessage:'No fue posible anular el pago.'});}
  private mostrarError(e:any){this.dialogs.error(e);}
}
