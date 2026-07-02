import frappe


def after_migrate():
	"""Set application logo for Navbar and Login/Website splash screen."""
	logo_path = "/assets/cryocord_storage_onboarding/images/logo.png"

	# Update Navbar Settings
	try:
		navbar_settings = frappe.get_doc("Navbar Settings")
		if navbar_settings.app_logo != logo_path:
			navbar_settings.app_logo = logo_path
			navbar_settings.save(ignore_permissions=True)
	except Exception:
		pass

	# Update Website Settings
	try:
		website_settings = frappe.get_doc("Website Settings")
		updated = False
		if website_settings.app_logo != logo_path:
			website_settings.app_logo = logo_path
			updated = True
		if website_settings.splash_image != logo_path:
			website_settings.splash_image = logo_path
			updated = True
		if updated:
			website_settings.save(ignore_permissions=True)
	except Exception:
		pass

	frappe.db.commit()
