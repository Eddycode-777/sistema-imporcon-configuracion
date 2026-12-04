import {CommonModule} from '@angular/common';
import {Component,inject,OnInit,signal} from '@angular/core';
import {FormsModule} from '@angular/forms';
import {RouterLink} from '@angular/router';
import {finalize} from 'rxjs';
import {PaginaVentas} from '../../../../../core/models/sales.models';
import {SalesService} from '../../../../../core/services/sales.service';
import {SalesDialogHostComponent} from '../shared/sales-dialog-host.component';
import {SalesDialogService} from '../shared/sales-dialog.service';

@Component({selector:'app-sales-list',standalone:true,imports:[CommonModule,FormsModule,RouterLink,SalesDialogHostComponent],templateUrl:'./sales-list.component.html',styleUrl:'./sales-list.component.scss'})
export class SalesListComponent implements OnInit{
  private readonly service=inject(SalesService);private readonly dialogs=inject(SalesDialogService);readonly pagina=signal<PaginaVentas|null>(null);readonly cargando=signal(false);
  q='';condicion='';estadoPago='';paginaActual=1;
  ngOnInit(){this.cargar();}
  cargar(){this.cargando.set(true);this.service.listarVentas({q:this.q,condicion_pago:this.condicion,estado_pago:this.estadoPago,pagina:this.paginaActual}).pipe(finalize(()=>this.cargando.set(false))).subscribe({next:r=>this.pagina.set(r),error:e=>this.dialogs.error(e,'No fue posible cargar las ventas.')});}
  limpiar(){this.q='';this.condicion='';this.estadoPago='';this.paginaActual=1;this.cargar();}
  etiqueta(e:string){return({sin_pago:'Sin pago',parcial:'Pago parcial',pagada:'Pagada'}as Record<string,string>)[e]||e;}
}
