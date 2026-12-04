import {CommonModule} from '@angular/common';
import {Component,computed,DestroyRef,inject,OnInit,signal} from '@angular/core';
import {takeUntilDestroyed} from '@angular/core/rxjs-interop';
import {RouterLink} from '@angular/router';
import {finalize,forkJoin} from 'rxjs';
import {DashboardAdminResumen,PeriodoDashboard} from '../../../../core/models/dashboard.models';
import {ModeloPredictivoDisponible,PlanificacionCompraGuardada} from '../../../../core/models/forecasting.models';
import {DashboardService} from '../../../../core/services/dashboard.service';
import {ForecastingService} from '../../../../core/services/forecasting.service';
import {TokenService} from '../../../../core/services/token.service';

interface PuntoGrafico{clave:string;etiqueta:string;monto:number;ventas:number;x:number;y:number}

@Component({selector:'app-overview',standalone:true,imports:[CommonModule,RouterLink],templateUrl:'./overview.component.html',styleUrls:['./overview.component.scss']})
export class OverviewComponent implements OnInit{
  private readonly api=inject(DashboardService);private readonly forecastingApi=inject(ForecastingService);private readonly token=inject(TokenService);private readonly destroyRef=inject(DestroyRef);
  readonly usuario=this.token.usuarioActual;readonly cargando=signal(true);readonly error=signal('');readonly resumen=signal<DashboardAdminResumen|null>(null);readonly periodo=signal<PeriodoDashboard>('mes');
  readonly cargandoPredictivo=signal(true);readonly errorPredictivo=signal('');readonly modelosPredictivos=signal<ModeloPredictivoDisponible[]>([]);readonly ultimaPlanificacion=signal<PlanificacionCompraGuardada|null>(null);
  readonly periodos:Array<{id:PeriodoDashboard;label:string}>=[{id:'hoy',label:'Hoy'},{id:'7d',label:'7 días'},{id:'mes',label:'Este mes'},{id:'6m',label:'6 meses'}];
  readonly fechaHoy=new Intl.DateTimeFormat('es-BO',{weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(new Date());
  readonly indicadores=computed(()=>{const k=this.resumen()?.kpis;return[
    {id:'ventas',titulo:'Ventas del periodo',valor:this.formatearBs(k?.ventas.monto||0),detalle:`${k?.ventas.cantidad||0} confirmadas${this.variacion(k?.ventas.variacion)}`,icono:'bx-money-withdraw',tono:'blue',ruta:'/dashboard/ventas/ventas'},
    {id:'pedidos',titulo:'Por preparar',valor:String(k?.preparacion.total||0),detalle:`${k?.preparacion.atrasados||0} atrasados`,icono:'bx-package',tono:'amber',ruta:'/dashboard/ventas/preparacion'},
    {id:'stock',titulo:'Inventario crítico',valor:String(k?.inventario.stock_bajo||0),detalle:`${k?.inventario.agotados||0} productos agotados`,icono:'bx-error-circle',tono:'red',ruta:'/dashboard/inventario'},
    {id:'cobros',titulo:'Por cobrar',valor:this.formatearBs(k?.cobros.total||0),detalle:`${this.formatearBs(k?.cobros.vencida||0)} vencidos`,icono:'bx-wallet',tono:'green',ruta:'/dashboard/ventas/cobros'},
  ]});
  readonly acciones=[
    {titulo:'Nueva venta',detalle:'Registrar una venta rápida',icono:'bx-cart-add',ruta:'/dashboard/ventas/nueva-venta',query:null},
    {titulo:'Nuevo pedido',detalle:'Reservar y asignar preparación',icono:'bx-clipboard',ruta:'/dashboard/ventas/pedidos',query:{nuevo:1}},
    {titulo:'Registrar pago',detalle:'Aplicar un cobro pendiente',icono:'bx-wallet',ruta:'/dashboard/ventas/cobros',query:null},
    {titulo:'Abastecimiento',detalle:'Gestionar compras e importaciones',icono:'bx-package',ruta:'/dashboard/importaciones',query:null},
  ];
  readonly graficoVentas=computed(()=>{const datos=this.resumen()?.serie_ventas||[];const max=Math.max(0,...datos.map(d=>Number(d.monto)));const izq=58,der=626,sup=22,inf=176,ancho=der-izq,alto=inf-sup;const puntos:PuntoGrafico[]=datos.map((d,i)=>({...d,monto:Number(d.monto),x:izq+(datos.length>1?ancho*i/(datos.length-1):ancho/2),y:inf-(Number(d.monto)/(max||1))*alto}));return{puntos,linea:puntos.map(p=>`${p.x},${p.y}`).join(' '),area:puntos.length?`${izq},${inf} ${puntos.map(p=>`${p.x},${p.y}`).join(' ')} ${der},${inf}`:'',maximo:max,medio:max/2,total:datos.reduce((s,d)=>s+Number(d.monto),0),totalVentas:datos.reduce((s,d)=>s+d.ventas,0)}});
  readonly graficoCondiciones=computed(()=>{const datos=this.resumen()?.ventas_por_condicion||[];const contado=datos.find(d=>d.condicion==='contado');const credito=datos.find(d=>d.condicion==='credito');const porcentajeContado=contado?.porcentaje||0;const total=datos.reduce((s,d)=>s+Number(d.monto),0);return{datos,total,porcentajeContado,gradiente:total?`conic-gradient(#168f83 0 ${porcentajeContado}%, #7857c6 ${porcentajeContado}% 100%)`:'conic-gradient(#e5e7eb 0 100%)'}});
  readonly estadoPredictivo=computed(()=>{const modelos=this.modelosPredictivos();return{total:modelos.length,favorables:modelos.filter(m=>m.estado==='favorable').length,cautela:modelos.filter(m=>m.estado==='cautela').length,noConcluyentes:modelos.filter(m=>m.estado==='no_concluyente').length}});
  readonly maxProducto=computed(()=>Math.max(1,...(this.resumen()?.productos_mas_vendidos||[]).map(p=>p.cantidad)));

  ngOnInit(){this.cargar();this.cargarEstadoPredictivo()}
  cargar(){this.cargando.set(true);this.error.set('');this.api.resumenAdministrador(this.periodo()).pipe(takeUntilDestroyed(this.destroyRef),finalize(()=>this.cargando.set(false))).subscribe({next:r=>this.resumen.set(r),error:e=>this.error.set(e?.error?.error||'No se pudo actualizar el resumen administrativo.')});}
  cargarEstadoPredictivo(){this.cargandoPredictivo.set(true);this.errorPredictivo.set('');forkJoin({modelos:this.forecastingApi.listarModelos(),planificaciones:this.forecastingApi.listarPlanificaciones()}).pipe(takeUntilDestroyed(this.destroyRef),finalize(()=>this.cargandoPredictivo.set(false))).subscribe({next:r=>{this.modelosPredictivos.set(r.modelos);this.ultimaPlanificacion.set(r.planificaciones.planificaciones[0]||null)},error:()=>this.errorPredictivo.set('No fue posible consultar el estado predictivo.')});}
  cambiarPeriodo(p:PeriodoDashboard){if(p===this.periodo())return;this.periodo.set(p);this.cargar()}
  nombreUsuario(){return this.usuario()?.nombre_completo?.split(' ')[0]||'equipo'}
  formatearBs(v:string|number){return`Bs ${Number(v||0).toLocaleString('es-BO',{minimumFractionDigits:2,maximumFractionDigits:2})}`}
  formatearEje(v:number){return v>=1_000_000?`Bs ${(v/1_000_000).toFixed(1)} M`:v>=1_000?`Bs ${(v/1_000).toFixed(1)} mil`:`Bs ${Math.round(v)}`}
  ultimaActualizacion(){const f=this.resumen()?.actualizado_en;return f?new Intl.DateTimeFormat('es-BO',{hour:'2-digit',minute:'2-digit'}).format(new Date(f)):'—'}
  etiquetaEstado(e:string){return({en_preparacion:'Planificación',en_gestion_con_agente:'Gestión',confirmado:'Confirmados'}as Record<string,string>)[e]||e}
  iconoEstado(e:string){return({en_preparacion:'bx-list-check',en_gestion_con_agente:'bx-conversation',confirmado:'bx-check-shield'}as Record<string,string>)[e]||'bx-package'}
  cantidadEstado(e:string){const estados=this.resumen()?.importaciones.estados;return estados?.[e as keyof typeof estados]||0}
  variacion(v:number|null|undefined){return v===null||v===undefined?' · sin periodo comparable':` · ${v>=0?'+':''}${v}%`}
}
