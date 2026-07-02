import frappe


@frappe.whitelist()
def get_agreement_status(name: str):
	"""Return current workflow state and full audit history for a Storage Agreement Request."""
	if not frappe.db.exists("Storage Agreement Request", name):
		frappe.throw("Storage Agreement Request not found.", frappe.DoesNotExistError)

	if not frappe.has_permission("Storage Agreement Request", ptype="read", doc=name):
		frappe.throw("Not permitted to view this record.", frappe.PermissionError)

	doc = frappe.get_doc("Storage Agreement Request", name)

	audit_entries = frappe.get_all(
		"Storage Agreement Audit Log",
		filters={"storage_agreement_request": name},
		fields=["from_state", "to_state", "action_by", "action_on", "reason"],
		order_by="action_on asc",
	)

	return {
		"name": doc.name,
		"customer": doc.customer,
		"sales_officer": doc.sales_officer,
		"workflow_state": doc.workflow_state,
		"total_amount": doc.total_amount,
		"approved_by": doc.approved_by,
		"approved_on": doc.approved_on,
		"audit_history": audit_entries,
	}
