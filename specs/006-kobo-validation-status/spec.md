# Feature Specification: Kobo Validation Status, Approval and Image Download

**Feature Branch**: `006-kobo-validation-status`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "The tool must let me filter the submissions that already have
an approved validation status, as shown in the 'validation' column of the Data view of the
Kobo web platform. It must let me show those submissions, or filter them out so I can review
the ones still pending approval. When the review of a submission is complete inside the tool,
the user must be able to approve it, changing its status in the Kobo project if possible. The
tool must also let the user download the images of the submissions to a folder of their
choice on their computer." (originally written in Spanish)

## Clarifications

### Session 2026-12-14

- Q: May a submission with Invalid images be approved? → A: Never; Approved only when every
  image of the submission is Valid.
- Q: Which statuses may the tool set? → A: Approved, Not approved and On hold, and change
  between them (including undoing an approval).
- Q: Which images are downloaded? → A: Both the current submission and a bulk download; for the
  bulk download the user chooses between all images and only the images evaluated as
  Valid in the tool (corrected by the user on 2026-12-14: "approved" means images with the
  Valid evaluation, not Approved submissions).

## Terminology

- **Submission**: one filled-in form, i.e. one row of the Kobo "Data" table. A submission can
  hold several images (several image questions and repeat groups).
- **Validation status**: the value shown in the "Validation" column of the Kobo Data table:
  **Approved**, **Not approved**, **On hold**, or empty (no status).
- **Pending approval**: any submission whose validation status is not Approved (empty,
  On hold or Not approved).
- **Review complete**: every image of the submission has a Valid or Invalid evaluation.
- **Fully valid**: the review is complete and every image of the submission is Valid.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Filter submissions by Kobo validation status (Priority: P1)

An evaluator loads a form and its data export. Many submissions were already approved in
Kobo by a colleague, so the evaluator only wants to see the ones still pending approval. They
choose "Pending approval" in a new "Kobo validation" filter and the viewer only shows images
of pending submissions. Later they switch to "Approved" to check what was already approved,
or to "All" to see everything. The validation status of the current submission is shown next
to the image details.

**Why this priority**: It removes duplicate work (re-reviewing submissions that are already
approved) and is useful even without signing in or changing anything in Kobo.

**Independent Test**: Load an export whose submissions have mixed validation statuses, pick
each filter option and check that the viewer and its counters only include images of the
matching submissions.

**Acceptance Scenarios**:

1. **Given** an export with approved, on-hold, not-approved and unvalidated submissions,
   **When** the evaluator selects "Pending approval", **Then** only images of on-hold,
   not-approved and unvalidated submissions are offered, and the counter shows how many
   submissions and images match.
2. **Given** the same export, **When** the evaluator selects "Approved", **Then** only images
   of approved submissions are offered.
3. **Given** the Kobo validation filter is combined with the existing evaluation-status and
   question filters, **When** the evaluator changes any of them, **Then** only images matching
   all filters are offered.
4. **Given** an export without a validation column (for example an older export), **When** it
   is loaded, **Then** every submission is treated as "no status" (pending) and the evaluator
   is told that the export carries no validation information.

---

### User Story 2 - Set a submission's validation status in Kobo (Priority: P1)

The evaluator has evaluated every image of a submission and all of them are Valid. The tool
shows that the submission is fully valid and offers an "Approve in Kobo" action. The
evaluator can also mark a submission as Not approved or On hold, or change a status set
earlier. When the evaluator
confirms, the tool changes the submission's validation status in the Kobo project to
Approved, shows a confirmation, and the submission now counts as Approved in the filters,
the summary and the exported report.

**Why this priority**: It is the main goal of the request: closing the loop in Kobo without
leaving the tool and without changing statuses one by one in the Kobo web page.

**Independent Test**: Sign in with an account that may validate submissions, evaluate all
images of one pending submission, approve it, and check in the Kobo web Data table that its
"Validation" column now shows Approved.

**Acceptance Scenarios**:

1. **Given** a pending, fully valid submission and the evaluator is signed in,
   **When** they choose "Approve in Kobo" and confirm, **Then** Kobo shows the submission as
   Approved and the tool shows "Submission <id> approved in Kobo".
2. **Given** a submission whose review is not complete, **When** the evaluator looks at the
   approval action, **Then** it is not available and the tool says how many images of the
   submission are still unevaluated.
3. **Given** a submission with at least one image evaluated as Invalid, **When** the evaluator
   looks at the approval action, **Then** it is not available and the tool says which images
   are Invalid; Not approved and On hold remain available.
4. **Given** the evaluator is not signed in, or their Kobo account may not validate
   submissions of this project, **When** they try to change a status, **Then** nothing changes in Kobo
   or in the tool and a plain-English message explains why (sign in / ask the project owner
   for the "validate submissions" permission).
5. **Given** Kobo cannot be reached, **When** the evaluator changes a status, **Then** the tool
   says the change was not applied, keeps the previous status and lets them retry.
6. **Given** the evaluator approved a submission and closes the tool, **When** they open it
   again with the same export, **Then** the submission still shows as Approved.
7. **Given** any submission and a signed-in evaluator, **When** they choose "Not approved" or
   "On hold" and confirm, **Then** Kobo shows the new status, whether or not the review is
   complete.
8. **Given** a submission already Approved (in the export or from the tool), **When** the
   evaluator changes it to Not approved or On hold and confirms, **Then** Kobo and the tool
   show the new status (this is how an approval is undone).
9. **Given** a submission that already has the status the evaluator picks, **When** they look
   at the actions, **Then** that status is shown as current and is not offered again.

---

### User Story 3 - Download submission images to a local folder (Priority: P2)

The evaluator needs the original photos on their computer (for example to share them or to
archive the good ones). They type or choose a destination folder and either download the
images of the current submission, or start a bulk download where they choose between **all
images** of the loaded export and **only the images evaluated as Valid**. The tool saves the
original image files into that folder, organized so each file can be traced back to its
form, submission and question. A progress indicator and a final summary tell them how many
files were saved, skipped or failed.

**Why this priority**: Valuable but independent from reviewing and approving; it can ship
after the P1 stories.

**Independent Test**: Sign in, give an empty folder, run a bulk download of Valid images only,
then download the current submission, and check that the folder contains one original file
per image, organized by form and submission, and that the summary counts match.

**Acceptance Scenarios**:

1. **Given** the evaluator is signed in and gives an existing or new folder path, **When** they
   choose "Download this submission", **Then** the original (full-resolution) image files of
   the current submission are saved under that folder and a summary shows saved, skipped and
   failed counts.
2. **Given** the same setup, **When** they start a bulk download and choose "All images",
   **Then** the original files of every image in the loaded export are saved; **when** they
   choose "Only Valid images", **Then** only images evaluated as Valid in the tool are saved
   (Invalid and unevaluated images are left out), whatever the submission's Kobo validation
   status. Before starting, the tool shows how many submissions and images the chosen option
   covers.
3. **Given** some files were already downloaded to that folder, **When** the evaluator
   downloads again, **Then** existing identical files are skipped and no existing file is
   overwritten.
4. **Given** the folder path is invalid or not writable, **When** the evaluator starts the
   download, **Then** nothing is downloaded and a clear message explains the problem.
5. **Given** some images cannot be downloaded (no access, deleted in Kobo, connection lost),
   **When** the download finishes, **Then** the other images are still saved and the summary
   lists the failed ones with the reason.
6. **Given** the evaluator is not signed in, **When** they try to download, **Then** the tool
   asks them to sign in first and downloads nothing.

---

### Edge Cases

- The export shows a status that Kobo has since changed (for example a colleague approved the
  submission after the export was made): the approval action still works; Kobo's answer to
  the change becomes the status shown.
- A submission has no image with an upload, or images that failed to upload: it still appears
  in the validation filter counts by submission, but has no images to show or download.
- A submission's images are spread over repeat-group sheets: they are all grouped under the
  same submission for the review-complete check, the approval and the download.
- The same status is applied twice (double click, two browser tabs): the second request
  leaves the status unchanged and reports no error.
- The validation column uses Kobo's internal codes instead of labels (for example
  `validation_status_approved`): both forms are recognized.
- Two images in the same submission and question have the same original file name: both are
  saved without overwriting each other.
- The download folder is on a slow or removable drive that disappears mid-download: files
  already saved stay, the rest are reported as failed, partial files are not left behind.
- Images hosted on a different Kobo server than the signed-in one cannot be approved or
  downloaded; the tool says which server to sign in to.

## Requirements *(mandatory)*

### Functional Requirements

**Validation status and filtering**

- **FR-001**: The tool MUST read each submission's validation status from the loaded data
  export and recognize Approved, Not approved, On hold and empty, whether written as labels
  or as Kobo's internal codes.
- **FR-002**: The tool MUST offer a "Kobo validation" filter with the options All, Approved and
  Pending approval, combinable with the existing filters.
- **FR-003**: The tool MUST show the current submission's validation status with the image
  details, and the number of matching submissions and images for the active filters.
- **FR-004**: When the export has no validation information, the tool MUST treat every
  submission as having no status and tell the evaluator so.

**Status changes**

- **FR-005**: The tool MUST show, for the current submission, whether its review is complete,
  how many of its images are still unevaluated and which are Invalid.
- **FR-006**: The tool MUST let a signed-in evaluator set a submission's validation status to
  Approved in the Kobo project only when the submission is fully valid (review complete and
  every image Valid), and only after an explicit confirmation.
- **FR-007**: The tool MUST change only the validation status of the chosen submission; it MUST
  NOT change any other submission data in Kobo.
- **FR-008**: The tool MUST report success or failure of every status change in plain English,
  and MUST keep showing the previous status when the change was not applied.
- **FR-009**: The tool MUST remember, across restarts, the status changes it applied (with who
  applied them and when), and show them in place of the export's older value for those
  submissions.
- **FR-010**: The exported Excel report MUST show the most recent known validation status of
  each submission and whether it was changed from the tool (by whom and when).
- **FR-011**: The tool MUST let a signed-in evaluator set Not approved or On hold on any
  submission at any time, after an explicit confirmation, including on submissions that are
  already Approved (this is how an approval is undone). The current status is never offered
  as an action. Removing a status (back to empty) is not offered.

**Image download**

- **FR-012**: The tool MUST let the evaluator enter a destination folder on their computer
  (created if it does not exist) and download the original, full-resolution image files,
  either of the current submission or in bulk.
- **FR-012a**: A bulk download MUST ask the evaluator to choose between "All images" of the
  loaded export and "Only Valid images" (images whose current evaluation in the tool is
  Valid), and MUST show how many submissions and images the choice covers before starting.
- **FR-013**: Downloaded files MUST be organized in a folder per form and per submission, with
  names that include the question and the original file name, so each file traces back to its
  form, submission and question.
- **FR-014**: The download MUST never overwrite an existing file, MUST skip files already saved
  identically, and MUST not leave partial files behind.
- **FR-015**: The download MUST show progress and finish with a summary of saved, skipped and
  failed files, listing each failure with its reason.
- **FR-016**: Approval and download MUST require a signed-in Kobo session for the server that
  hosts the submission, reusing the existing sign-in; credentials MUST never be written to
  disk or into downloaded files.

### Key Entities

- **Submission**: one filled-in form; identified by its Kobo submission id and project; groups
  all its image records; has a validation status and a review-complete state derived from the
  evaluations of its images.
- **Validation status**: Approved, Not approved, On hold or none; comes from the export and may
  be overridden by a status change applied from the tool.
- **Status change**: a change applied from the tool to one submission: new status, evaluator,
  date and time, outcome. Kept locally so it survives restarts and appears in reports.
- **Image download**: a run that saves original files to a chosen folder; has a destination,
  the list of images, and saved / skipped / failed results.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the "Pending approval" filter, 100% of the images offered belong to
  submissions that are not Approved, and no image of an Approved submission is offered.
- **SC-002**: An evaluator can approve a fully valid submission in under 15 seconds from the
  last image evaluation, without opening the Kobo web page.
- **SC-003**: 100% of status changes confirmed in the tool appear in the Kobo web Data table;
  100% of failed changes leave the status unchanged and show a reason; 0 submissions with an
  Invalid or unevaluated image are approved from the tool.
- **SC-004**: A bulk download of "Only Valid images" saves Valid images only (0 Invalid or
  unevaluated images), and downloading the images of 100 submissions completes without
  manual steps; every saved file can be traced to its form, submission and question by its location and
  name alone.
- **SC-005**: Re-running a download into the same folder overwrites 0 files and re-downloads 0
  files that were already saved.

## Assumptions

- The validation status comes from the data export loaded by the user; to see changes made by
  other people in Kobo after the export, the user loads a newer export. Status changes made
  from the tool are kept locally and shown immediately.
- Approving requires that the signed-in Kobo account has permission to validate submissions in
  the project; the tool does not manage Kobo permissions.
- Changing a validation status in Kobo is a new capability: the project's current rules state
  that the tool does not change Kobo validation statuses, so those rules must be amended as
  part of this feature.
- The Kobo project and submission can be identified from data already in the export (image
  links and submission id); no extra file is needed.
- Downloaded images are field data: the default download folder (if one is proposed) is outside
  version control, and downloaded files are never committed.
- Downloads use the original files stored in Kobo, not the resized copies used for display.
- "Only Valid images" in the download refers to the evaluation made in the tool (Valid), not to
  the submission's Kobo validation status.
- Not approved and On hold do not require the review to be complete, because they are used to
  stop or park a submission; only Approved requires a fully valid submission.
