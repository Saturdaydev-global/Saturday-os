import test from 'node:test';
import assert from 'node:assert/strict';
import {businessTimestamp} from '../frontend/src/business-format.ts';
import {reportCsv} from '../frontend/src/report-csv.ts';
test('Odoo UTC timestamps cross the correct Colombo day; business dates stay unchanged',()=>{
 assert.equal(businessTimestamp('2026-12-08 19:00:00'),'09/12/2026, 00:30');
 assert.equal(businessTimestamp('2026-12-09'),'2026-12-09');
 assert.equal(businessTimestamp('not a datetime'),'—');
});
test('CSV has explicit columns, CRLF, escapes quotes, and neutralizes formula text',()=>{
 const csv=reportCsv(['Name','Amount'],[['=HYPERLINK("x")',-5],['A, B',10],[' +2',0]]);
 assert.equal(csv,'\uFEFF"Name","Amount"\r\n"\'=HYPERLINK(""x"")","-5"\r\n"A, B","10"\r\n"\' +2","0"\r\n');
 assert.throws(()=>reportCsv(['Name'],[['a','b']]),/columns/);
});
