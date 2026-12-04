import { CommonModule } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { PedidoVenta } from '../../../../../core/models/sales.models';
import { SalesService } from '../../../../../core/services/sales.service';
import { SalesDialogHostComponent } from '../shared/sales-dialog-host.component';
import { SalesDialogService } from '../shared/sales-dialog.service';

@Component({selector:'app-order-detail',standalone:true,imports:[CommonModule,FormsModule,RouterLink,SalesDialogHostComponent],templateUrl:'./order-detail.component.html',styleUrl:'./order-detail.component.scss'})
export class OrderDetailComponent implements OnInit{
  private readonly service=inject(SalesService);private readonly route=inject(ActivatedRoute);private readonly dialogs=inject(SalesDialogService);
  readonly pedido=signal<PedidoVenta|null>(null);readonly cargando=signal(true);readonly procesando=signal(false);readonly modalCancelar=signal(false);
  id=0;motivoCancelacion='';
  ngOnInit(){this.id=Number(this.route.snapshot.paramMap.get('id'));this.service.detalle(this.id).pipe(finalize(()=>this.cargando.set(false))).subscribe({next:p=>this.pedido.set(p),error:e=>this.mostrarError(e)});}
  cancelar(){if(this.motivoCancelacion.trim().length<3){this.dialogs.error(null,'Explique el motivo de cancelación.');return;}this.dialogs.confirm({title:'Cancelar pedido',message:'El pedido será cancelado y su stock reservado quedará disponible nuevamente. ¿Deseas continuar?',confirmText:'Cancelar pedido',request:()=>{this.procesando.set(true);return this.service.cancelar(this.id,this.motivoCancelacion).pipe(finalize(()=>this.procesando.set(false)));},successMessage:'El pedido fue cancelado y la reserva de stock se liberó correctamente.',onSuccess:p=>{this.pedido.set(p);this.modalCancelar.set(false);},errorMessage:'No fue posible cancelar el pedido.'});}
  etiquetaEstado(e:string){return({borrador:'Borrador',pendiente_preparacion:'Pendiente de preparación',en_preparacion:'En preparación',preparado:'Preparado',cancelado:'Cancelado',convertido_venta:'Convertido a venta'} as Record<string,string>)[e]||e;}
  private mostrarError(e:any){this.dialogs.error(e);}
}
