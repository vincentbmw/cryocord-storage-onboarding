import frappe
from frappe.model.document import Document
from frappe.utils import flt


class StorageAgreementRequest(Document):
	def validate(self) -> None:
		if not self.requested_packages:
			frappe.throw("At least one requested storage package is required.")

		subtotal = 0.0
		for row in self.requested_packages:
			row.amount = flt(row.qty) * flt(row.unit_price)
			subtotal += row.amount

		discount_amount = subtotal * flt(self.discount_percent) / 100
		self.total_amount = subtotal - discount_amount
