# Copyright (c) 2026, Vincent Benedict Mars Wihono and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, now_datetime


def execute(filters=None):
	"""
	Script Report to list all Storage Agreement Requests in 'Pending Approval' state
	with their wait times (Age in Days) since they entered Pending Approval.
	"""
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{
			"label": _("Request ID"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Storage Agreement Request",
			"width": 180,
		},
		{
			"label": _("Customer"),
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"width": 180,
		},
		{
			"label": _("Sales Officer"),
			"fieldname": "sales_officer",
			"fieldtype": "Link",
			"options": "User",
			"width": 150,
		},
		{
			"label": _("Created On"),
			"fieldname": "creation",
			"fieldtype": "Datetime",
			"width": 160,
		},
		{
			"label": _("Entered Pending Approval On"),
			"fieldname": "pending_since",
			"fieldtype": "Datetime",
			"width": 180,
		},
		{
			"label": _("Age (Days)"),
			"fieldname": "age_days",
			"fieldtype": "Int",
			"width": 100,
		},
	]


def get_data(filters=None):
	# Design Rationale:
	# A Script Report is selected here to allow a custom SQL join that calculates wait times
	# based on the Storage Agreement Audit Log. This is much more accurate than using the
	# 'creation' timestamp of the request itself, which only indicates when the draft was saved,
	# not when it was submitted for approval.
	#
	# We perform a LEFT JOIN against a subquery that retrieves the LATEST ('MAX(action_on)')
	# transition to 'Pending Approval' for each request. This handles the scenario where a
	# request might enter 'Pending Approval' multiple times (e.g. if a future workflow revision
	# transition from Rejected to Draft is implemented).
	#
	# If no transition log is found (e.g. for legacy or patched documents), we fallback
	# to using the document's 'creation' date as the start timestamp.
	query = """
		SELECT
			sar.name,
			sar.customer,
			sar.sales_officer,
			sar.creation,
			al.action_on AS pending_since
		FROM
			`tabStorage Agreement Request` sar
		LEFT JOIN (
			SELECT
				storage_agreement_request,
				MAX(action_on) AS action_on
			FROM
				`tabStorage Agreement Audit Log`
			WHERE
				to_state = 'Pending Approval'
			GROUP BY
				storage_agreement_request
		) al ON sar.name = al.storage_agreement_request
		WHERE
			sar.workflow_state = 'Pending Approval'
		ORDER BY
			sar.creation DESC
	"""
	raw_records = frappe.db.sql(query, as_dict=True)

	data = []
	for r in raw_records:
		# Enforce document-level read permission checks to ensure that the user
		# only views records they are authorized to access.
		if frappe.has_permission("Storage Agreement Request", "read", r.name):
			start_time = r.pending_since or r.creation
			r.age_days = date_diff(now_datetime(), start_time)
			data.append(r)

	return data
