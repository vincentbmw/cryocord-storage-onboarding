import frappe
from frappe.model.document import Document
from frappe.utils import flt, now_datetime


VALID_WORKFLOW_TRANSITIONS = {
	("Draft", "Pending Approval"),
	("Pending Approval", "Approved"),
	("Pending Approval", "Rejected"),
	("Approved", "Ready"),
	("Ready", "Closed"),
}
SELF_REVIEW_TRANSITIONS = {
	("Pending Approval", "Approved"),
	("Pending Approval", "Rejected"),
}
IMMUTABLE_WORKFLOW_STATES = {"Approved", "Rejected", "Ready", "Closed"}
IGNORED_IMMUTABILITY_FIELDS = {
	"_assign",
	"_comments",
	"_liked_by",
	"creation",
	"docstatus",
	"idx",
	"modified",
	"modified_by",
	"owner",
	"workflow_state",
}
CHILD_TABLE_IMMUTABILITY_FIELDS = {
	"requested_packages": ("package_type", "duration_years", "unit_price", "qty", "amount"),
}


class StorageAgreementRequest(Document):
	def before_save(self) -> None:
		old_doc = self.get_doc_before_save()

		if old_doc is None:
			if not self.workflow_state:
				self.workflow_state = "Draft"
				return

			transition = ("Draft", self.workflow_state)
			if transition == ("Draft", "Draft"):
				return
			if transition not in VALID_WORKFLOW_TRANSITIONS:
				frappe.throw(f"Workflow transition from Draft to {self.workflow_state} is not allowed.")

			self.flags.audit_transition_after_insert = transition
			return

		old_state = old_doc.workflow_state or "Draft"
		if not self.workflow_state:
			self.workflow_state = old_state
		new_state = self.workflow_state
		transition = (old_state, new_state)

		if old_state == new_state:
			self._enforce_immutable_fields(old_doc, old_state, transition)
			return

		if transition not in VALID_WORKFLOW_TRANSITIONS:
			frappe.throw(f"Workflow transition from {old_state} to {new_state} is not allowed.")

		if transition in SELF_REVIEW_TRANSITIONS and frappe.session.user == self.sales_officer:
			frappe.throw("Cannot approve/reject your own request.")

		if new_state == "Rejected" and not (self.rejection_reason or "").strip():
			frappe.throw("Rejection reason is required when rejecting a request.")

		self._enforce_immutable_fields(old_doc, old_state, transition)

		if new_state == "Approved":
			self._set_approval_details()

		self._create_audit_log(old_state, new_state)

	def after_insert(self) -> None:
		transition = self.flags.get("audit_transition_after_insert")
		if not transition:
			return

		self._create_audit_log(transition[0], transition[1])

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

	def _enforce_immutable_fields(self, old_doc: Document, old_state: str, transition: tuple[str, str]) -> None:
		if old_state not in IMMUTABLE_WORKFLOW_STATES:
			return

		changed_fields = self._get_changed_business_fields(old_doc)
		if not changed_fields:
			return

		if transition in VALID_WORKFLOW_TRANSITIONS and changed_fields == ["workflow_state"]:
			return

		frappe.throw(
			"Cannot modify fields after approval except through an allowed workflow_state transition. "
			f"Changed fields: {', '.join(changed_fields)}."
		)

	def _get_changed_business_fields(self, old_doc: Document) -> list[str]:
		changed_fields = []
		for field in self.meta.fields:
			fieldname = field.fieldname
			if fieldname in IGNORED_IMMUTABILITY_FIELDS:
				continue

			if field.fieldtype == "Table":
				if self._normalize_child_rows(fieldname, old_doc.get(fieldname)) != self._normalize_child_rows(
					fieldname, self.get(fieldname)
				):
					changed_fields.append(fieldname)
				continue

			if old_doc.get(fieldname) != self.get(fieldname):
				changed_fields.append(fieldname)

		if old_doc.workflow_state != self.workflow_state:
			changed_fields.append("workflow_state")

		return changed_fields

	def _normalize_child_rows(self, table_fieldname: str, rows) -> list[dict]:
		normalized_rows = []
		for row in rows or []:
			row_data = {
				fieldname: row.get(fieldname)
				for fieldname in CHILD_TABLE_IMMUTABILITY_FIELDS.get(table_fieldname, ())
			}
			normalized_rows.append(row_data)
		return normalized_rows

	def _set_approval_details(self) -> None:
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()

	def _create_audit_log(self, from_state: str, to_state: str) -> None:
		if not self.name:
			return

		frappe.get_doc(
			{
				"doctype": "Storage Agreement Audit Log",
				"storage_agreement_request": self.name,
				"from_state": from_state,
				"to_state": to_state,
				"action_by": frappe.session.user,
				"action_on": now_datetime(),
				"reason": self.rejection_reason if to_state == "Rejected" else None,
			}
		).insert(ignore_permissions=True)
