import { HttpClient, HttpErrorResponse, HttpHeaders } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, tap, throwError } from 'rxjs';

/** Where the FastAPI backend runs (see backend/README.md). */
export const API_URL = 'http://localhost:8000';

/** A product as GET /products returns it. */
export interface ApiProduct {
  id: number;
  sku: string;
  name: string;
  category: string | null;
  supplier: string | null;
  category_id: number | null;
  supplier_id: number | null;
  unit_cost: number;
  unit_price: number;
  reorder_point: number;
  quantity: number;
  is_active: boolean;
}

/** What POST /products accepts. Only name and quantity are required. */
export interface NewProduct {
  name: string;
  quantity: number;
  sku?: string;
  reorder_point?: number;
  unit_price?: number;
  unit_cost?: number;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user_id: number;
  full_name: string;
  role: 'owner' | 'staff';
}

const SESSION_KEY = 'nstock.session';

@Injectable({ providedIn: 'root' })
export class InventoryService {
  private readonly http = inject(HttpClient);

  /** The signed-in user, or null. Kept in sessionStorage so a page refresh doesn't log you out. */
  session: LoginResponse | null = this.loadSession();

  get isLoggedIn(): boolean {
    return this.session !== null;
  }

  login(email: string, password: string): Observable<LoginResponse> {
    return this.http.post<LoginResponse>(`${API_URL}/login`, { email, password }).pipe(
      tap(session => {
        this.session = session;
        try { sessionStorage.setItem(SESSION_KEY, JSON.stringify(session)); } catch { /* storage unavailable */ }
      })
    );
  }

  logout(): void {
    this.session = null;
    try { sessionStorage.removeItem(SESSION_KEY); } catch { /* storage unavailable */ }
  }

  getProducts(): Observable<ApiProduct[]> {
    return this.http
      .get<ApiProduct[]>(`${API_URL}/products`, { headers: this.authHeaders() })
      .pipe(catchError(err => this.handleError(err)));
  }

  addProduct(product: NewProduct): Observable<{ message: string; product: Partial<ApiProduct> }> {
    return this.http
      .post<{ message: string; product: Partial<ApiProduct> }>(`${API_URL}/products`, product, { headers: this.authHeaders() })
      .pipe(catchError(err => this.handleError(err)));
  }

  private authHeaders(): HttpHeaders {
    const token = this.session?.access_token;
    return token ? new HttpHeaders({ Authorization: `Bearer ${token}` }) : new HttpHeaders();
  }

  /** A 401 means the token expired (they last 60 minutes): sign out so the login screen shows. */
  private handleError(err: HttpErrorResponse): Observable<never> {
    if (err.status === 401) {
      this.logout();
    }
    return throwError(() => err);
  }

  private loadSession(): LoginResponse | null {
    try {
      const saved = sessionStorage.getItem(SESSION_KEY);
      return saved ? (JSON.parse(saved) as LoginResponse) : null;
    } catch {
      return null;
    }
  }
}
