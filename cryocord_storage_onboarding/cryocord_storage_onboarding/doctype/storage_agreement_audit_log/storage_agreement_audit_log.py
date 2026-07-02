import frappe
from frappe.model.document import Document


class StorageAgreementAuditLog(Document):
	def validate(self) -> None:
		if not self.is_new():
			frappe.throw("Audit log entries cannot be modified after creation.")

	def on_trash(self) -> None:
		frappe.throw("Audit log entries cannot be deleted.")
