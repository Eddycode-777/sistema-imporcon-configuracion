import {CommonModule} from '@angular/common';
import {Component,computed,inject,OnInit,signal} from '@angular/core';
import {FormsModule} from '@angular/forms';
import {ActivatedRoute,RouterLink} from '@angular/router';
import {finalize,mergeMap,of,throwError} from 'rxjs';
import {FrecuenciaPlanPago,Venta} from '../../../../../core/models/sales.models';
import {SalesService} from '../../../../../core/services/sales.service';
import {TokenService} from '../../../../../core/services/token.service';
import {SalesDialogHostComponent} from '../shared/sales-dialog-host.component';
import {SalesDialogService} from '../shared/sales-dialog.service';

@Component({selector:'app-sale-detail',standalone:true,imports:[CommonModule,FormsModule,RouterLink,SalesDialogHostComponent],templateUrl:'./sale-detail.component.html',styleUrl:'./sale-detail.component.scss'})
export class SaleDetailComponent implements OnInit{
 private readonly service=inject(SalesService);private readonly route=inject(ActivatedRoute);private readonly token=inject(TokenService);private readonly dialogs=inject(SalesDialogService);readonly venta=signal<Venta|null>(null);readonly guardandoPlan=signal(false);readonly esAdmin=computed(()=>this.token.usuarioActual()?.nombre_rol==='ADMINISTRADOR');
 correo='';frecuencia:FrecuenciaPlanPago='mensual';numeroCuotas=1;fechaPrimeraCuota='';tasaInteresMensual=0;
 private get id(){return Number(this.route.snapshot.paramMap.get('id'));}
 ngOnInit(){const manana=new Date();manana.setDate(manana.getDate()+1);this.fechaPrimeraCuota=this.fechaLocal(manana);this.cargar();}
 cargar(){this.service.venta(this.id).subscribe({next:v=>{this.venta.set(v);this.correo=v.cliente_correo||'';},error:e=>this.mostrarError(e,'No fue posible cargar la venta.')});}
 crearPlan(){const v=this.venta();if(!v||!this.esAdmin())return;if(this.numeroCuotas<1||!this.fechaPrimeraCuota||this.fechaPrimeraCuota<=this.fechaLocal(new Date())||this.tasaInteresMensual<0){this.dialogs.error(null,'Complete correctamente los datos del plan. La primera cuota debe tener una fecha futura.');return;}this.dialogs.confirm({title:'Crear plan de pagos',message:`Se crearán ${this.numeroCuotas} cuota(s) para esta venta. ¿Deseas continuar?`,confirmText:'Crear plan',request:()=>{this.guardandoPlan.set(true);return this.service.crearPlanPago(v.id_venta,{frecuencia:this.numeroCuotas===1?'mensual':this.frecuencia,numero_cuotas:this.numeroCuotas,fecha_primera_cuota:this.fechaPrimeraCuota,tasa_interes_mensual:this.tasaInteresMensual}).pipe(finalize(()=>this.guardandoPlan.set(false)));},successMessage:'El plan de pagos fue creado correctamente.',onSuccess:()=>this.cargar(),errorMessage:'No se pudo crear el plan.'});}
 documento(){const v=this.venta();if(!v)return;this.service.documentoVenta(v.id_venta).subscribe({next:b=>{const url=URL.createObjectURL(b);window.open(url,'_blank');setTimeout(()=>URL.revokeObjectURL(url),60000);},error:e=>this.mostrarError(e,'No se pudo generar el ticket.')});}
 enviar(){const v=this.venta();if(!v||!this.correo){this.dialogs.error(null,'Ingrese un correo válido.');return;}this.dialogs.confirm({title:'Enviar comprobante',message:`Se enviará el comprobante de venta a ${this.correo}.`,confirmText:'Enviar comprobante',request:()=>this.service.enviarDocumento('venta',v.id_venta,this.correo).pipe(mergeMap(r=>r.estado==='enviado'?of(r):throwError(()=>({error:{error:r.error||'El correo falló; la venta permanece confirmada.'}})))),successMessage:'El comprobante fue enviado correctamente.',errorMessage:'No se pudo solicitar el envío.'});}
 private fechaLocal(fecha:Date){const y=fecha.getFullYear(),m=String(fecha.getMonth()+1).padStart(2,'0'),d=String(fecha.getDate()).padStart(2,'0');return `${y}-${m}-${d}`;}
 private mostrarError(e:any,alternativa:string){this.dialogs.error(e,alternativa);}
}
