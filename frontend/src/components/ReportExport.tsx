import {useState} from 'react';
import {reportCsv,type CsvCell} from '../report-csv';

export function ReportExport({title,filename,headers,rows}:{title:string;filename:string;headers:readonly string[];rows:readonly (readonly CsvCell[])[]}) {
  const [error,setError]=useState('');
  function download(){
    setError('');
    if(!navigator.onLine||document.hidden){setError('Reconnect before exporting the report page.');return;}
    try{
      const url=URL.createObjectURL(new Blob([reportCsv(headers,rows)],{type:'text/csv;charset=utf-8'}));
      const link=document.createElement('a');
      link.href=url;link.download=filename;link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch{setError('Could not export this report page.');}
  }
  return <div className="report-export"><button className="secondary" type="button" disabled={!rows.length} onClick={download}>Export {title} page (CSV)</button>{error&&<p role="alert">{error}</p>}</div>;
}
