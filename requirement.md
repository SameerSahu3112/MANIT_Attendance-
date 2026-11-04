1.⁠ ⁠Fix Login and Database Errors

•⁠  ⁠Resolve the “UNIQUE constraint failed” error occurring during login or user registration.
•⁠  ⁠Inspect the database schema, unique constraints, and authentication logic.
•⁠  ⁠Prevent duplicate records while ensuring existing users can log in successfully.
•⁠  ⁠Handle database errors gracefully and display meaningful error messages.

2.⁠ ⁠Fix QR Code Generation for Multiple Classes

•⁠  ⁠Investigate why generating an attendance QR code sometimes displays or combines data from two different classes.
•⁠  ⁠Ensure each QR code is associated with exactly one professor, one class, one section, and one attendance session.
•⁠  ⁠Prevent data from other classes or sections from appearing in the same QR code.
•⁠  ⁠Validate the class and section information before generating the QR code.

3.⁠ ⁠Add Section-Specific Attendance Filtering

•⁠  ⁠Provide professors with a dedicated filter to select their assigned class and section before starting attendance.
•⁠  ⁠Once a section is selected, display only the students registered in that section.
•⁠  ⁠Generate a CSV report containing student names or IDs, attendance status (Present or Absent), and total attendance counts.
•⁠  ⁠Calculate the number of present and absent students using the database records for the selected section only.
•⁠  ⁠Ensure that attendance data from other sections cannot affect the report.

4.⁠ ⁠Implement Unique Professor IDs and Access Control

•⁠  ⁠Assign every professor a unique, system-generated professor ID.
•⁠  ⁠Link each professor's account to their authorized classes and sections.
•⁠  ⁠Restrict professors to generating QR codes and managing attendance only for the classes and sections assigned to them.
•⁠  ⁠Prevent students from generating attendance QR codes or accessing professor-only features.
•⁠  ⁠Implement server-side authorization rather than relying solely on frontend restrictions.

5.⁠ ⁠Prevent Fake or Unauthorized QR Code Generation

•⁠  ⁠Investigate ways students could exploit the system to generate fake QR codes or manipulate attendance.
•⁠  ⁠Allow QR code generation only through an authenticated professor account with the required permissions.
•⁠  ⁠Associate every QR code with a unique attendance session.
•⁠  ⁠Use secure, short-lived QR codes with server-side validation and expiration.
•⁠  ⁠Prevent unauthorized reuse of expired QR codes and duplicate attendance submissions.
•⁠  ⁠Validate student identity and enrollment before recording attendance.
•⁠  ⁠Record the professor ID, class ID, section ID, session ID, and timestamp for every attendance event.

6.⁠ ⁠Database Integrity and Testing

•⁠  ⁠Enforce appropriate foreign-key relationships and unique constraints.
•⁠  ⁠Ensure that a student cannot be marked present multiple times in the same attendance session.
•⁠  ⁠Prevent cross-section data leakage and unauthorized attendance modifications.
•⁠  ⁠Test login, registration, QR generation, attendance marking, CSV export, and professor permissions.
•⁠  ⁠Add tests for duplicate records, simultaneous requests, invalid QR codes, expired sessions, and unauthorized access.