const localDateTime = new Intl.DateTimeFormat('en-GB', {
  timeZone:'Asia/Colombo', year:'numeric', month:'2-digit', day:'2-digit',
  hour:'2-digit', minute:'2-digit', hourCycle:'h23',
});

// Odoo's naive datetime strings are UTC; plain business dates are already local.
export function businessTimestamp(value:string):string {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const normalized=/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(\.\d+)?$/.test(value)
    ? value.replace(' ','T')+'Z' : value;
  if(!/Z$|[+-]\d{2}:\d{2}$/.test(normalized))return '—';
  const date=new Date(normalized);
  return Number.isNaN(date.getTime())?'—':localDateTime.format(date);
}
