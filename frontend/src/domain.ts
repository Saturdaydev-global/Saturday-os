export function stockQuery(template: number, warehouse: number, selected: Record<number, number>, page = 1): string {
  const params = new URLSearchParams({template_id:String(template),warehouse_id:String(warehouse),page:String(page)});
  const ids = [...new Set(Object.values(selected).filter(id => Number.isSafeInteger(id) && id > 0))].sort((a,b)=>a-b);
  if(ids.length) params.set('values',ids.join(','));
  return `/sat/api/stock?${params}`;
}
export function canFulfil(available: number, input: string): boolean | null {
  if (!/^\d+$/.test(input.trim())) return null;
  const quantity = Number(input);
  if (!Number.isSafeInteger(quantity) || quantity <= 0 || !Number.isFinite(available)) return null;
  return available >= quantity;
}
export function formatQuantity(n: number): string {
  return new Intl.NumberFormat('en-LK',{maximumFractionDigits:3}).format(n);
}
