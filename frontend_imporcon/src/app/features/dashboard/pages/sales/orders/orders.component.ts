import { CommonModule } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { GuardarPedidoPayload, OpcionesPedidos, PaginaPedidos, ProductoPedidoOpcion } from '../../../../../core/models/sales.models';
import { SalesService } from '../../../../../core/services/sales.service';
import { SalesDialogHostComponent } from '../shared/sales-dialog-host.component';
import { SalesDialogService } from '../shared/sales-dialog.service';
import { TokenService } from '../../../../../core/services/token.service';

@Component({selector:'app-sales-orders',standalone:true,imports:[CommonModule,FormsModule,RouterLink,SalesDialogHostComponent],templateUrl:'./orders.component.html',styleUrl:'./orders.component.scss'})
export class OrdersComponent implements OnInit{
  private readonly service=inject(SalesService);private readonly router=inject(Router);private readonly route=inject(ActivatedRoute);private readonly dialogs=inject(SalesDialogService);private readonly token=inject(TokenService);
  readonly esAdmin=()=>this.token.usuarioActual()?.nombre_rol==='ADMINISTRADOR';
  readonly pagina=signal<PaginaPedidos|null>(null);readonly opciones=signal<OpcionesPedidos|null>(null);readonly cargando=signal(false);readonly guardando=signal(false);readonly modal=signal(false);
  q='';estado='';paginaActual=1;productoId:number|null=null;presentacionId:number|null=null;cantidad=1;
  form:GuardarPedidoPayload=this.nuevoForm();
  ngOnInit(){this.cargar();if(this.esAdmin())this.service.opciones().subscribe({next:r=>this.opciones.set(r),error:e=>this.mostrarError(e)});if(this.esAdmin()&&this.route.snapshot.queryParamMap.get('nuevo')==='1')this.abrir();}
  cargar(){this.cargando.set(true);this.service.listar({q:this.q,estado:this.estado,pagina:this.paginaActual}).pipe(finalize(()=>this.cargando.set(false))).subscribe({next:r=>this.pagina.set(r),error:e=>this.mostrarError(e)});}
  limpiar(){this.q='';this.estado='';this.paginaActual=1;this.cargar();}
  abrir(){this.form=this.nuevoForm();this.productoId=null;this.presentacionId=null;this.cantidad=1;this.modal.set(true);}
  cerrar(){this.modal.set(false);}
  clienteSeleccionado(){return this.opciones()?.clientes.find(c=>c.id_cliente===this.form.cliente_id);}
  productoSeleccionado():ProductoPedidoOpcion|undefined{return this.opciones()?.productos.find(p=>p.id_producto===this.productoId);}
  agregarLinea(){const p=this.productoSeleccionado();const pr=p?.presentaciones.find(x=>x.id_presentacion===this.presentacionId);if(!p||!pr||this.cantidad<1){this.dialogs.error(null,'Seleccione producto, presentación y una cantidad válida.');return;}const existente=this.form.lineas.find(l=>l.producto_id===p.id_producto&&l.presentacion_id===pr.id_presentacion);if(existente)existente.cantidad+=this.cantidad;else this.form.lineas.push({producto_id:p.id_producto,presentacion_id:pr.id_presentacion,cantidad:this.cantidad});this.productoId=null;this.presentacionId=null;this.cantidad=1;}
  quitarLinea(i:number){this.form.lineas.splice(i,1);}
  lineaNombre(linea:{producto_id:number;presentacion_id:number}){const p=this.opciones()?.productos.find(x=>x.id_producto===linea.producto_id);const pr=p?.presentaciones.find(x=>x.id_presentacion===linea.presentacion_id);return `${p?.nombre||'Producto'} · ${pr?.nombre||'Presentación'}`;}
  togglePreparador(id:number,activo:boolean){this.form.preparador_ids=activo?[...new Set([...this.form.preparador_ids,id])]:this.form.preparador_ids.filter(x=>x!==id);}
  crear(){if(!this.form.cliente_id||!this.form.fecha_hora_entrega||!this.form.lineas.length||!this.form.preparador_ids.length){this.dialogs.error(null,'Complete cliente, entrega, productos y al menos un preparador.');return;}this.dialogs.confirm({title:'Crear pedido',message:'Se reservará el stock y el pedido ya no podrá editarse. ¿Deseas continuar?',confirmText:'Crear pedido',request:()=>{this.guardando.set(true);return this.service.crearYReservar(this.form).pipe(finalize(()=>this.guardando.set(false)));},successMessage:'El pedido fue creado y su stock quedó reservado correctamente.',onSuccess:()=>this.modal.set(false),afterAccept:p=>this.router.navigate(['/dashboard/ventas/pedidos',p.id_pedido]),errorMessage:'No fue posible crear el pedido.'});}
  etiquetaEstado(e:string){return ({borrador:'Borrador',pendiente_preparacion:'Pendiente',en_preparacion:'En preparación',preparado:'Preparado',cancelado:'Cancelado',convertido_venta:'Convertido a venta'} as Record<string,string>)[e]||e;}
  private nuevoForm():GuardarPedidoPayload{const d=new Date(Date.now()+86400000);d.setMinutes(0,0,0);return{cliente_id:null,fecha_hora_entrega:this.local(d),observaciones:'',lineas:[],preparador_ids:[],clave_idempotencia:crypto.randomUUID()};}
  private local(d:Date){const z=(n:number)=>String(n).padStart(2,'0');return`${d.getFullYear()}-${z(d.getMonth()+1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`;}
  private mostrarError(e:any){this.dialogs.error(e);}
}
