export type CsvCell=string|number|null|undefined;

function cell(value:CsvCell):string {
  let text=value==null?'':String(value);
  // Spreadsheet formula injection: preserve numeric values, neutralize text.
  if(typeof value==='string'&&/^[\s\uFEFF]*[=+\-@]|^[\t\r\n]/.test(text))text="'"+text;
  return '"'+text.replaceAll('"','""')+'"';
}

export function reportCsv(headers:readonly string[],rows:readonly (readonly CsvCell[])[]):string {
  if(rows.some(row=>row.length!==headers.length))throw Error('Report columns do not match.');
  return '\uFEFF'+[headers,...rows].map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n';
}
