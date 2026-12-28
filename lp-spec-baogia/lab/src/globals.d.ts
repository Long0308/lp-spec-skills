// Khai báo các biến toàn cục mà vỏ index.html nạp bằng <script> cổ điển trước bundle của lab:
//   data/da1-lab.js      → globalThis.LP_LAB.da1      (dữ liệu đo từ Revit)
//   data/da1.js          → globalThis.LP_DU_AN.da1    (dữ liệu báo giá — CHỈ ĐỌC, chép từ web/data)
//   core/bao-gia-core.js → globalThis.LPBaoGiaCore    (lõi tính giá — CHỈ ĐỌC, chép từ web/core)
import type { RawLabData } from './data.ts';

export interface QuoteFloor {
  ten: string;
  khoi: string;
  nhom: string;
  dt_tmdv: number;
  dt_can_ho: number;
  dt_pccc: number;
  dt_san: number;
  can_a: number;
  can_b: number;
}

export interface QuotePrice { ten: string; gia_tri: number; dvt: string; trang_thai: string }

export interface QuoteProject {
  ma: string;
  ten: string;
  dia_diem: string;
  lod: string;
  nguon_dien_tich: string;
  tang: QuoteFloor[];
  don_gia: Record<string, QuotePrice>;
  phuong_an: Array<{ so: number; ten: string; mo_ta: string }>;
  muc?: Array<{ ma: string; loai: string; ten: string }>;
}

export interface QuoteResult {
  option: number;
  optionName: string;
  subtotal: number;
  vatRate: number;
  vat: number;
  total: number;
  perM2: number;
  warnings: string[];
  ratios: { podium: number; tower: number };
  area: { total: number; byKhoi: Record<string, { area: number; tmdv: number; floors: number; apartmentsByTower: number[] }> };
  sections: Array<{ code: string; name: string; inScope: boolean; total: number }>;
}

export interface FloorBreakdown {
  name: string;
  khoi: string;
  nhom: string;
  area: number;
  tmdv: number;
  apartmentsByTower: number[];
  apartments: number;
  parts: { KT: number; KC: number; P: number; F: number; M: number; E: number; XD: number; CB: number; PKT: number };
  mep: number;
  total: number;
}

export interface BaoGiaCore {
  version: string;
  computeQuote(project: QuoteProject, prices: Record<string, number> | undefined, option: number): QuoteResult;
  computeFloorBreakdown(project: QuoteProject, prices: Record<string, number> | undefined, option: number): FloorBreakdown[];
  areaSummary(project: QuoteProject): QuoteResult['area'];
  formatVnd(n: number): string;
  formatNumber(n: number, digits?: number): string;
  formatPercent(ratio: number, digits?: number): string;
}

declare global {
  interface Window {
    LP_LAB?: Record<string, RawLabData>;
    LP_DU_AN?: Record<string, QuoteProject>;
    LPBaoGiaCore?: BaoGiaCore;
  }
}
