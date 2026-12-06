import React from 'react';

const sections = [
  {title: 'Raw materials', links: [
    ['Material stock', 'saturday_ops.action_raw_materials'],
    ['Stock movements', 'saturday_ops.action_material_history'],
  ]},
  {title: 'Suppliers and purchases', links: [
    ['Suppliers', 'saturday_ops.action_supplier_profiles'],
    ['Purchase orders', 'purchase.purchase_form_action'],
    ['Receive goods', 'stock.action_picking_tree_incoming'],
    ['Supplier bills and payments', 'account.action_move_in_invoice_type'],
  ]},
  {title: 'Utilities', links: [
    ['Utility accounts', 'saturday_ops.action_utility_accounts'],
    ['Utility bills and payments', 'saturday_ops.action_utility_bills'],
  ]},
];

export function Purchasing() {
  return <div className="shell">
    <aside>
      <div className="nav-title">Operations</div>
      <a className="nav" href="/sat/">Stock finder</a>
      <a className="nav active" href="/sat/?area=purchasing" aria-current="page">Purchasing and expenses</a>
      <a className="nav" href="/odoo">Management ↗</a>
      <div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
    </aside>
    <main>
      <h1>Purchasing and expenses</h1>
      <p className="small">Transactions open in Odoo. Access depends on your assigned role.</p>
      {sections.map(section => <section key={section.title} style={{marginBottom: 24}}>
        <h2>{section.title}</h2>
        <div className="table-wrap"><table><tbody>
          {section.links.map(([label, action]) => <tr key={action}><td>
            <a href={`/odoo/action-${action}`}>{label}</a>
          </td></tr>)}
        </tbody></table></div>
      </section>)}
    </main>
  </div>;
}
