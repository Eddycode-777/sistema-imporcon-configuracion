import {HttpClient,HttpParams} from '@angular/common/http';
import {inject,Injectable} from '@angular/core';
import {Observable} from 'rxjs';
import {environment} from '../../../environments/environment';
import {DashboardAdminResumen,PeriodoDashboard} from '../models/dashboard.models';

@Injectable({providedIn:'root'})
export class DashboardService{
  private readonly http=inject(HttpClient);private readonly base=`${environment.apiUrl}/dashboard`;
  resumenAdministrador(periodo:PeriodoDashboard):Observable<DashboardAdminResumen>{return this.http.get<DashboardAdminResumen>(`${this.base}/administrador/resumen/`,{params:new HttpParams().set('periodo',periodo)});}
}
