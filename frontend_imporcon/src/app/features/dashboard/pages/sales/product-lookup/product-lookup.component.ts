import {CommonModule} from '@angular/common';
import {AfterViewInit,Component,ElementRef,ViewChild,inject,signal} from '@angular/core';
import {FormsModule} from '@angular/forms';
import {RouterLink} from '@angular/router';
import {finalize} from 'rxjs';
import {ConsultaProductoCodigo} from '../../../../../core/models/sales.models';
import {SalesService} from '../../../../../core/services/sales.service';

@Component({
  selector:'app-product-lookup',
  standalone:true,
  imports:[CommonModule,FormsModule,RouterLink],
  templateUrl:'./product-lookup.component.html',
  styleUrl:'./product-lookup.component.scss',
})
export class ProductLookupComponent implements AfterViewInit{
  private readonly service=inject(SalesService);
  @ViewChild('codigoInput') codigoInput?:ElementRef<HTMLInputElement>;
  readonly resultado=signal<ConsultaProductoCodigo|null>(null);
  readonly cargando=signal(false);
  readonly error=signal('');
  codigo='';
  imagenFallida=false;

  ngAfterViewInit(){this.enfocar();}

  buscar(){
    const valor=this.codigo.trim();
    if(!valor){this.error.set('Escanee o escriba un código.');this.enfocar();return;}
    this.cargando.set(true);
    this.error.set('');
    this.resultado.set(null);
    this.imagenFallida=false;
    this.service.consultarProducto(valor).pipe(finalize(()=>{this.cargando.set(false);this.enfocar();})).subscribe({
      next:r=>{this.resultado.set(r);this.codigo='';},
      error:e=>{this.error.set(e?.error?.error||'No se encontró un producto con ese código.');this.codigo='';},
    });
  }

  limpiar(){this.codigo='';this.resultado.set(null);this.error.set('');this.imagenFallida=false;this.enfocar();}
  etiquetaSimbologia(valor:string){return valor==='ean13'?'EAN-13':'Code 128';}
  private enfocar(){setTimeout(()=>{this.codigoInput?.nativeElement.focus();this.codigoInput?.nativeElement.select();});}
}
