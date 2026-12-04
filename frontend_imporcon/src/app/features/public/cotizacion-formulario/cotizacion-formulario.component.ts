import { CommonModule } from '@angular/common';
import { Component, inject, OnDestroy, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { finalize } from 'rxjs';
import { FormularioCotizacion } from '../../../core/models/supply.models';
import { SupplyService } from '../../../core/services/supply.service';

@Component({ selector: 'app-cotizacion-formulario', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './cotizacion-formulario.component.html', styleUrls: ['./cotizacion-formulario.component.scss', './cotizacion-formulario.response.scss'] })
export class CotizacionFormularioComponent implements OnInit, OnDestroy {
  private readonly api=inject(SupplyService); private readonly route=inject(ActivatedRoute); readonly token=this.route.snapshot.paramMap.get('token')??'';
  readonly formulario=signal<FormularioCotizacion|null>(null); readonly cargando=signal(true); readonly enviando=signal(false); readonly completado=signal(false); readonly error=signal('');
  respuestas:Record<number,{id_item:number;precio_unitario_rmb:string|null;proveedor_texto:string;disponibilidad:'disponible'|'agotado'|'no_encontrado';comentario_agente:string}>={};
  fotos:Record<number,File|null>={};
  vistasFoto:Record<number,string>={};
  ngOnInit():void{this.api.abrirFormulario(this.token).pipe(finalize(()=>this.cargando.set(false))).subscribe({next:f=>{this.formulario.set(f);for(const i of f.items){this.respuestas[i.id_item]={id_item:i.id_item,precio_unitario_rmb:'',proveedor_texto:'',disponibilidad:'disponible',comentario_agente:''};this.fotos[i.id_item]=null;}},error:e=>this.error.set(e?.error?.error||'Este enlace no está disponible o ya fue utilizado.')});}
  ngOnDestroy():void{for(const vista of Object.values(this.vistasFoto))URL.revokeObjectURL(vista);}
  seleccionarFoto(event:Event,idItem:number):void{const input=event.target as HTMLInputElement;const archivo=input.files?.[0]??null;if(!archivo)return;if(!archivo.type.startsWith('image/')){this.error.set('Selecciona un archivo de imagen válido.');input.value='';return;}if(archivo.size>5*1024*1024){this.error.set('La imagen no puede superar 5 MB.');input.value='';return;}this.quitarFoto(idItem,false);this.fotos[idItem]=archivo;this.vistasFoto[idItem]=URL.createObjectURL(archivo);this.error.set('');}
  quitarFoto(idItem:number,limpiar=true):void{const vista=this.vistasFoto[idItem];if(vista)URL.revokeObjectURL(vista);delete this.vistasFoto[idItem];this.fotos[idItem]=null;const input=document.getElementById(`foto${idItem}`) as HTMLInputElement|null;if(input)input.value='';if(limpiar)this.error.set('');}
  cambiarDisponibilidad(idItem:number):void{if(this.respuestas[idItem].disponibilidad!=='disponible')this.respuestas[idItem].precio_unitario_rmb=null;}
  cantidadSolicitada(item:FormularioCotizacion['items'][number]):number{return Number(item.tipo==='aumento_cantidad'?item.cantidad_adicional:item.cantidad_actual)||0;}
  cantidadResultante(item:FormularioCotizacion['items'][number]):number{return (Number(item.cantidad_actual)||0)+(Number(item.cantidad_adicional)||0);}
  totalCotizado(item:FormularioCotizacion['items'][number]):number{return this.cantidadSolicitada(item)*(Number(this.respuestas[item.id_item]?.precio_unitario_rmb)||0);}
  enviar():void{const respuestas=Object.values(this.respuestas);if(respuestas.some(r=>r.disponibilidad==='disponible'&&(!r.precio_unitario_rmb||Number(r.precio_unitario_rmb)<0))){this.error.set('Completa un precio válido para cada producto disponible.');return;}this.enviando.set(true);this.error.set('');this.api.responderFormulario(this.token,respuestas,this.fotos).pipe(finalize(()=>this.enviando.set(false))).subscribe({next:()=>this.completado.set(true),error:e=>this.error.set(e?.error?.error||this.extraerError(e?.error)||'No se pudo enviar la cotización. Revisa los datos e intenta nuevamente.')});}
  tipo(v:string):string{return({nuevo_producto:'Producto nuevo',aumento_cantidad:'Aumento solicitado',recotizacion:'Confirmación de precio'}as any)[v]??v;}
  private extraerError(valor:any):string{if(!valor||typeof valor!=='object')return'';const primero=Object.values(valor)[0];if(Array.isArray(primero))return String(primero[0]);return typeof primero==='object'?this.extraerError(primero):String(primero??'');}
}
