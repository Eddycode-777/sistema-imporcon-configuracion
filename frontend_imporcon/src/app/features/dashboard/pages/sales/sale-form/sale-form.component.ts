import {CommonModule} from '@angular/common';
import {Component,inject,OnInit,signal} from '@angular/core';
import {FormsModule} from '@angular/forms';
import {ActivatedRoute,Router,RouterLink} from '@angular/router';
import {finalize,forkJoin} from 'rxjs';
import {ConfirmarVentaPayload,FrecuenciaPlanPago,MedioPagoPayload,OpcionesVentas,PedidoVenta,ProductoPedidoOpcion} from '../../../../../core/models/sales.models';
import {SalesService} from '../../../../../core/services/sales.service';
import {SalesDialogHostComponent} from '../shared/sales-dialog-host.component';
import {SalesDialogService} from '../shared/sales-dialog.service';

@Component({selector:'app-sale-form',standalone:true,imports:[CommonModule,FormsModule,RouterLink,SalesDialogHostComponent],templateUrl:'./sale-form.component.html',styleUrl:'./sale-form.component.scss'})
export class SaleFormComponent implements OnInit{
  private readonly service=inject(SalesService);
  private readonly route=inject(ActivatedRoute);
  private readonly router=inject(Router);
  private readonly dialogs=inject(SalesDialogService);
  readonly opciones=signal<OpcionesVentas|null>(null);
  readonly pedido=signal<PedidoVenta|null>(null);
  readonly guardando=signal(false);

  pedidoId:number|null=null;
  clienteId:number|null=null;
  condicion:'contado'|'credito'='contado';
  descuento=0;
  notaFisica='';
  productoId:number|null=null;
  presentacionId:number|null=null;
  cantidad=1;
  medioPago:MedioPagoPayload['medio']='efectivo';
  efectivoRecibido=0;
  montoPago=0;
  referenciaPago='';
  frecuencia:FrecuenciaPlanPago='mensual';
  numeroCuotas=1;
  fechaPrimeraCuota='';
  tasaInteresMensual=0;
  lineas:Array<{producto_id:number;presentacion_id:number;cantidad:number}>=[];

  ngOnInit(){
    const manana=new Date();
    manana.setDate(manana.getDate()+1);
    this.fechaPrimeraCuota=this.fechaLocal(manana);
    this.pedidoId=Number(this.route.snapshot.queryParamMap.get('pedido_id'))||null;
    if(this.pedidoId){
      forkJoin({opciones:this.service.opcionesVentas(),pedido:this.service.detalle(this.pedidoId)}).subscribe({
        next:r=>{
          this.opciones.set(r.opciones);
          this.pedido.set(r.pedido);
          this.clienteId=r.pedido.cliente_id;
          this.lineas=r.pedido.detalles.map(d=>({producto_id:d.producto_id,presentacion_id:d.presentacion_id,cantidad:d.cantidad_vigente}));
          this.cargarDescuento();
        },
        error:e=>this.mostrarError(e),
      });
    }else{
      this.service.opcionesVentas().subscribe({next:r=>this.opciones.set(r),error:e=>this.mostrarError(e)});
    }
  }

  cliente(){return this.opciones()?.clientes.find(c=>c.id_cliente===this.clienteId);}
  producto():ProductoPedidoOpcion|undefined{return this.opciones()?.productos.find(p=>p.id_producto===this.productoId);}
  motivoCreditoNoDisponible(){
    const cliente=this.cliente();
    if(!cliente)return '';
    if(cliente.estado_credito!=='habilitado')return 'El crédito del cliente está suspendido.';
    if(cliente.creditos_activos>=cliente.limite_creditos_activos)return `El cliente alcanzó su límite de ${cliente.limite_creditos_activos} créditos activos.`;
    if(Number(cliente.cupo_credito_disponible_bs)<=0)return `El cliente alcanzó su límite de deuda de Bs ${Number(cliente.limite_credito_bs).toFixed(2)}.`;
    if(!cliente.ci?.trim())return 'El cliente necesita una cédula registrada para comprar a crédito.';
    return '';
  }
  cargarDescuento(){
    this.descuento=Number(this.cliente()?.descuento_habitual||0);
    if(this.condicion==='credito'&&this.motivoCreditoNoDisponible())this.condicion='contado';
  }
  agregar(){
    const p=this.producto(),pr=p?.presentaciones.find(x=>x.id_presentacion===this.presentacionId);
    if(!p||!pr||this.cantidad<1){this.dialogs.error(null,'Seleccione producto, presentación y cantidad.');return;}
    const existente=this.lineas.find(l=>l.producto_id===p.id_producto&&l.presentacion_id===pr.id_presentacion);
    existente?existente.cantidad+=this.cantidad:this.lineas.push({producto_id:p.id_producto,presentacion_id:pr.id_presentacion,cantidad:this.cantidad});
    this.productoId=null;this.presentacionId=null;this.cantidad=1;
  }
  quitar(i:number){if(!this.pedidoId)this.lineas.splice(i,1);}
  info(l:{producto_id:number;presentacion_id:number}){
    const p=this.opciones()?.productos.find(x=>x.id_producto===l.producto_id);
    const pr=p?.presentaciones.find(x=>x.id_presentacion===l.presentacion_id);
    const d=this.pedido()?.detalles.find(x=>x.producto_id===l.producto_id&&x.presentacion_id===l.presentacion_id);
    const factor=d?.factor_base||pr?.factor_base||1;
    return {nombre:p?.nombre||d?.producto_nombre||'Producto',presentacion:pr?.nombre||d?.presentacion_nombre||'Presentación',factor,precio:Number(d?.precio_base??pr?.precio_base??0)*factor};
  }
  subtotal(){return this.lineas.reduce((s,l)=>s+this.info(l).precio*l.cantidad,0);}
  total(){return Math.round(this.subtotal()*(1-this.descuento/100)*100)/100;}
  montoAplicado(){
    const ingresado=this.medioPago==='efectivo'?this.efectivoRecibido:this.montoPago;
    return Math.max(0,Math.min(this.total(),Math.round(Number(ingresado||0)*100)/100));
  }
  cambio(){return this.medioPago==='efectivo'?Math.max(0,Math.round((this.efectivoRecibido-this.total())*100)/100):0;}
  saldoFinanciar(){return Math.max(0,Math.round((this.total()-this.montoAplicado())*100)/100);}
  frecuenciaPlan():FrecuenciaPlanPago{return this.numeroCuotas===1?'mensual':this.frecuencia;}
  interesPlan(){const meses={semanal:this.numeroCuotas*7/30,quincenal:this.numeroCuotas/2,mensual:this.numeroCuotas}[this.frecuenciaPlan()];return Math.round(this.saldoFinanciar()*this.tasaInteresMensual/100*meses*100)/100;}
  totalPlan(){return Math.round((this.saldoFinanciar()+this.interesPlan())*100)/100;}

  confirmar(){
    const cliente=this.cliente();
    if(!cliente||!this.lineas.length){this.dialogs.error(null,'Seleccione un cliente y agregue productos.');return;}
    if(this.condicion==='credito'&&!cliente.ci?.trim()){this.dialogs.error(null,'El cliente necesita una cédula registrada para comprar a crédito.');return;}
    if(this.condicion==='credito'&&!cliente.puede_nuevo_credito){this.dialogs.error(null,'El cliente no tiene capacidad para un nuevo crédito. Revise su estado, cantidad de créditos y límite de deuda.');return;}
    const ingresado=this.medioPago==='efectivo'?this.efectivoRecibido:this.montoPago;
    if(Number(ingresado||0)<0){this.dialogs.error(null,'El monto del pago no puede ser negativo.');return;}
    if(this.medioPago!=='efectivo'&&this.montoPago>this.total()){this.dialogs.error(null,'El monto pagado no puede superar el total de la venta.');return;}
    const cubierto=this.montoAplicado();
    if(this.condicion==='contado'&&Math.abs(cubierto-this.total())>.009){this.dialogs.error(null,`La venta al contado debe cubrir Bs ${this.total().toFixed(2)}.`);return;}
    if(this.condicion==='credito'){
      if(this.totalPlan()>Number(cliente.cupo_credito_disponible_bs)){this.dialogs.error(null,`El total del plan supera el cupo disponible de Bs ${Number(cliente.cupo_credito_disponible_bs).toFixed(2)}.`);return;}
      if(cubierto>=this.total()){this.dialogs.error(null,'Si pagará todo ahora, seleccione la condición Contado.');return;}
      if(this.numeroCuotas<1||this.numeroCuotas>120||!Number.isInteger(this.numeroCuotas)){this.dialogs.error(null,'La cantidad de cuotas debe ser un número entero entre 1 y 120.');return;}
      if(!this.fechaPrimeraCuota||this.fechaPrimeraCuota<=this.fechaLocal(new Date())){this.dialogs.error(null,'La primera cuota debe tener una fecha futura.');return;}
      if(this.tasaInteresMensual<0||this.tasaInteresMensual>100){this.dialogs.error(null,'El interés mensual debe estar entre 0% y 100%.');return;}
    }
    const medios:MedioPagoPayload[]=cubierto>0?[{
      medio:this.medioPago,
      monto_aplicado:cubierto,
      monto_recibido:this.medioPago==='efectivo'?this.efectivoRecibido:cubierto,
      referencia:this.medioPago==='efectivo'?'':this.referenciaPago,
    }]:[];
    const payload:ConfirmarVentaPayload={
      cliente_id:this.clienteId,pedido_id:this.pedidoId,condicion_pago:this.condicion,
      identidad_verificada:true,numero_nota_fisica:this.notaFisica||null,
      lineas:this.pedidoId?[]:this.lineas,medios,
      plan_pago:this.condicion==='credito'?{frecuencia:this.frecuenciaPlan(),numero_cuotas:this.numeroCuotas,fecha_primera_cuota:this.fechaPrimeraCuota,tasa_interes_mensual:this.tasaInteresMensual}:null,
      clave_idempotencia:crypto.randomUUID(),
    };
    this.dialogs.confirm({
      title:'Confirmar venta',
      message:`Se confirmará la venta de ${cliente.nombre_completo} por Bs ${this.total().toFixed(2)} como ${this.condicion==='credito'?'crédito':'contado'}. ¿Deseas continuar?`,
      confirmText:'Confirmar venta',
      request:()=>{this.guardando.set(true);const op=this.pedidoId?this.service.convertirPedido(this.pedidoId,payload):this.service.confirmarVenta(payload);return op.pipe(finalize(()=>this.guardando.set(false)));},
      successMessage:'La venta fue confirmada correctamente y sus movimientos quedaron registrados.',
      afterAccept:v=>this.router.navigate(['/dashboard/ventas/ventas',v.id_venta]),
      errorMessage:'No fue posible confirmar la venta.',
    });
  }

  private fechaLocal(fecha:Date){const y=fecha.getFullYear(),m=String(fecha.getMonth()+1).padStart(2,'0'),d=String(fecha.getDate()).padStart(2,'0');return `${y}-${m}-${d}`;}
  private mostrarError(e:any){this.dialogs.error(e,'No fue posible confirmar la venta.');}
}
