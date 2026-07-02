# CryoCord Storage Onboarding

Custom Frappe app for CryoCord-style CRM storage onboarding. This application manages the lifecycle of storage agreement requests, ensuring role-based access control, strict server-side workflow transition validations, separation of duties, and an append-only audit trail.

---

## Setup & Installation

### Prerequisites

- Frappe Framework v15
- ERPNext v15 installed on the target site
- A running bench site

### Installation

Install the app on your bench and site:
```bash
cd /path/to/frappe-bench
source env/bin/activate

bench get-app https://github.com/vincentbmw/cryocord-storage-onboarding.git --branch main
bench --site {SITE_NAME} install-app cryocord_storage_onboarding
bench --site {SITE_NAME} migrate
bench restart
```

---

## Data Model & Design Rationale

### 1. ERPNext Standard Reuse (`Customer`)
Instead of recreating a custom client/customer directory, the application reuses the standard ERPNext `Customer` DocType. 
*   **Why?** `Customer` is deeply integrated into ERPNext core accounting, invoicing, contacts, and addresses. Recreating this from scratch violates DRY and breaks downstream core compatibility.
*   **Permissions:** Custom roles (`Sales Officer`, `Operations Manager`) are granted read-only permissions to `Customer` via a standard `Custom DocPerm` exported as a fixture.

### 2. DocType Hierarchy
*   **Parent:** `Storage Agreement Request` (Standard Document)
*   **Child Table:** `Requested Storage Package` (Table Document)
    *   **Why a Child Table?** Packages represent specific lines of the request. They do not exist independently, are deleted with the parent request, do not require independent permissions (they inherit parent's), and are only modified in the context of the parent onboarding request.
*   **Audit Trail:** `Storage Agreement Audit Log` (Standard Document)
    *   **Why?** An append-only historical log documenting every workflow state change. It has zero permissions defined for normal roles; insertion is handled exclusively via server-side Python bypassing permissions.

---

## Workflow & Server-Side Logic

The workflow manages the onboarding request lifecycle using the following state transitions:

*   **Normal Successful Path:** `Draft` → `Pending Approval` → `Approved` → `Ready` → `Closed`
*   **Rejection Path:** `Draft` → `Pending Approval` → `Rejected` (where `Rejected` is a terminal state in this version).

`Storage Agreement Request` is intentionally not a submittable DocType. All Workflow States use `docstatus = 0`, and the approval lifecycle is controlled entirely through the custom `workflow_state` field instead of Frappe's built-in submit/cancel mechanism. Keeping two overlapping state systems on the same DocType is a classic source of workflow bugs, especially when API writes, Desk workflow actions, and controller validation all touch the same record.

### Separation of Duties (Self-Approval Prevention)
The `sales_officer` field is auto-set to the creator of the request and is protected against unauthorized user manipulation. The Python controller compares the current session user against this `sales_officer` field during approval or rejection transitions, throwing a permission error if they match.

### Why Server-Side Validation Is Still Required
Frappe Workflow controls the normal Desk UI flow, but it is not enough by itself because documents can also be modified through REST API calls, scripts, imports, or server-side code. For that reason, every critical rule is enforced in the DocType controller as well.

The Python controller validates state transitions, separation of duties, package line validity, rejection reason requirements, and immutability of approved or closed records. The Workflow improves usability, while the controller protects the data integrity boundary.

---

## Role & Permission Matrix

The table below outlines how permissions and transitions are enforced across roles:

| Business Role | Frappe Role | Allowed Actions | Workflow Transitions | Enforcement Mechanism |
| :--- | :--- | :--- | :--- | :--- |
| **Sales Officer** | `Sales Officer` | Read, Create, Edit Drafts | `Draft` → `Pending Approval` | **Role Permissions:** Limits creation & drafts.<br>**Workflow & Python:** Limits transitions & blocks self-approval. |
| **Operations Manager** | `Operations Manager` | Read, Review, Approve/Reject, Mark Ready, Close | `Pending Approval` → `Approved`/`Rejected`<br>`Approved` → `Ready`<br>`Ready` → `Closed` | **Role Permissions:** Non-creation and non-deletion permissions.<br>**Workflow & Python:** Limits transitions, blocks self-approval, enforces field immutability. |
| **System Manager** | `System Manager` | Administrative read/write on `Storage Agreement Request` only; no submit/cancel because the DocType is not submittable. `Storage Agreement Audit Log` remains read-only even for System Manager. | Administrative access to valid workflow transitions | **Role Permissions:** Grants administrative access to request records while preserving append-only audit log behavior; no role can directly write or delete audit log entries through the UI. |

*Note: The `create` and `delete` permissions were explicitly removed from the `Operations Manager` role to enforce the Principle of Least Privilege (PoLP), as their primary responsibility is to review and process requests rather than create or destroy them.*

---

## Audit Trail Guarantees & Limits

### What it Guarantees:
1.  **Application-Layer Immutability:** The `Storage Agreement Audit Log` controller implements a strict `validate` guard (`not self.is_new()`) and `on_trash` hook. This prevents edits or deletions through normal Frappe document operations, including Desk and authenticated API calls.
2.  **Workflow Transition Traceability:** Every state transition performed through the application workflow records who performed the action, when it happened, the previous state, the new state, the reason, and the linked request.

### What it Does Not Guarantee:
1.  **Direct Administrative Access:** It cannot prevent direct database access, bench console access, code changes, or server-level administrative access from modifying or deleting audit records.
2.  **Full Field-Level History:** It tracks workflow state transitions only. Fine-grained field-level revisions are left to Frappe's standard `track_changes` mechanism.

### Production Hardening:
In a high-security compliance environment, you can write the database log output to an external, write-once-read-many (WORM) logger or an external log aggregator (e.g., AWS CloudWatch or Syslog server) to prevent DBA tamper/deletion logs.

---

## Report

The app includes one standard Script Report:

### Pending Approvals by Age

This report displays all storage agreement requests currently in the `Pending Approval` state and calculates how long they have been waiting.

**Columns include:**
*   Request ID (`name`)
*   Customer (`customer`)
*   Sales Officer (`sales_officer`)
*   Created On (`creation`)
*   Entered Pending Approval On (`pending_since`)
*   Age (Days) (`age_days`)

**Logic & Rationale:**
The report calculates the waiting age by querying the latest transition to the `Pending Approval` state in the `Storage Agreement Audit Log` table (`MAX(action_on)` grouped by request). This avoids using the request's document creation date, which could be misleading if the request spent days in the `Draft` state before submission. If no audit entry exists, it falls back to the creation date.

---

## REST API Endpoint

The whitelisted REST API endpoint retrieves a record's current state and its transition history:
`GET /api/method/cryocord_storage_onboarding.api.get_agreement_status`

*   **Parameters:** `name` (String) - The ID of the request (e.g., `SAR-2026-00001`).
*   **Security:** Requires authentication (no guest access allowed). It calls `frappe.has_permission` internally to ensure that the calling session user has read permissions to the document.

---

## How to Test the Core Flow

1.  Create or select an existing ERPNext Customer.
2.  Login as a user with the `Sales Officer` role (e.g. `sales@test.local`).
3.  Create a new `Storage Agreement Request`.
4.  Add at least one `Requested Storage Package` row.
5.  Submit the request for approval (transitions state to `Pending Approval`).
6.  Login as a different user with the `Operations Manager` role (e.g. `ops@test.local`).
7.  Approve or reject the request (confirm rejection reason is mandatory when rejecting).
8.  Check that a `Storage Agreement Audit Log` entry was created and is visible to the Administrator.
9.  Open the `Pending Approvals by Age` report to see requests currently awaiting review.
10. Call the REST API endpoint with an authenticated session to verify status and history payload:
    ```bash
    curl -X GET "http://localhost:8000/api/method/cryocord_storage_onboarding.api.get_agreement_status?name=SAR-2026-00001" \
      -H "Authorization: token <api_key>:<api_secret>"
    ```

---

## Assumptions

- A customer record already exists before a storage agreement request is created.
- Sales Officers initiate requests, while Operations Managers review and approve them.
- Rejected requests are terminal in this version.
- Pricing in this assessment is modeled at request level only and does not create invoices or sales orders.
- The app focuses on CRM handover and approval readiness, not downstream billing or laboratory operations.

---

## Production-Readiness Note

### What Happens During `bench migrate`?
1.  Frappe scans `modules.txt` and python packages to locate all doctype schemas (`.json` files).
2.  Schema changes are synced into the database (e.g., column addition, index creations).
3.  Standard workflow and report fixtures (`is_standard: "Yes"`) are loaded or synchronized from files into the database.
4.  Fixtures defined under `hooks.py`, such as `Custom DocPerm` records and Workflow-related records, are synchronized on the site.

### Syncing Fixtures
Fixtures are declared in `hooks.py` and exported using `bench export-fixtures`. They populate JSON files under the `fixtures/` directory, allowing them to be automatically imported on new deployments during `bench migrate`.

### Fixtures vs. Patches
*   **Fixtures:** Used for declarative configuration (e.g., custom fields, custom permissions, workflow states) that can be overwritten and re-imported cleanly.
*   **Patches:** Used for one-time procedural migrations (e.g., transforming existing data, migrating database schemas, renaming fields) that cannot be safely achieved through simple declarative merges.

### Backup & Restore Strategy
Before applying the app to a production environment:
1.  **Backup database and site configurations:**
    ```bash
    bench --site {SITE_NAME} backup --with-files
    ```
2.  If migration fails, you can restore the backup to return the database to a consistent state:
    ```bash
    bench --site {SITE_NAME} restore [path/to/backup.sql]
    ```

---

## Upgrade-Safety

This custom app is designed to remain upgrade-safe by keeping all custom logic, DocTypes, reports, workflows, and fixtures outside ERPNext core.
1.  **De-coupled codebase:** All code and doctypes live inside `apps/cryocord_storage_onboarding`, leaving `apps/frappe` and `apps/erpnext` unmodified.
2.  **Fixtures for core customisation:** Enhancements to the core `Customer` doctype (e.g., read permission overrides) are deployed as Custom DocPerm fixtures, keeping them decoupled from core source files.

---

## With More Time

1.  **Workflow Revise Transition:** Currently, `Rejected` is a terminal state. With more time, we would implement a transition from `Rejected` back to `Draft` allowing Sales Officers to edit and resubmit the request.
2.  **External Audit Ledger:** Integrating the audit trail with a cryptographically verifiable external blockchain or immutable log service (like AWS QLDB) to prevent DBA tamper attempts.

---

## Development History

The repository is committed incrementally to show the build sequence: initial app scaffold, data model, permissions, server-side workflow guards, audit trail, report, API endpoint, and documentation.
