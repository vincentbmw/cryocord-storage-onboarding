import frappe
from frappe.model.document import Document
from frappe.utils import flt


class StorageAgreementRequest(Document):
	def validate(self) -> None:
		if not self.requested_packages:
			frappe.throw("At least one requested storage package is required.")

		discount_percent = flt(self.discount_percent)
		if discount_percent < 0 or discount_percent > 100:
			frappe.throw("Discount Percent must be between 0 and 100.")

		subtotal = 0.0
		for row in self.requested_packages:
			qty = flt(row.qty)
			unit_price = flt(row.unit_price)
			row_label = f"row {row.idx} ({row.package_type or 'No Package Type'})"

			if qty <= 0:
				frappe.throw(f"Qty must be greater than 0 for {row_label}.")
			if unit_price < 0:
				frappe.throw(f"Unit Price cannot be negative for {row_label}.")

			row.amount = qty * unit_price
			subtotal += row.amount

		discount_amount = subtotal * discount_percent / 100
		self.total_amount = subtotal - discount_amount
