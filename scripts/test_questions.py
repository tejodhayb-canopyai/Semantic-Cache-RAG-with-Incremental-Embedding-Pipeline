"""
Test questions for cache hit/miss analysis.
Based on actual UIC/University of Illinois Business & Finance payroll policies in:
  - data/hr/confidential: Underpayments, Employment Agreements, Employee Awards,
    Overpayments, Taxable Fringe Benefits, Separation Vacation/Sick
  - data/hr/policies: Unit Payroll Contact, New Unit Timesheets, Banner/ANA Setup,
    Change Employee Job, Unclaimed Checks, Employee Work Time, Tip Income

Structure: list of (question, cluster_id) for semantic similarity grouping.
Clusters: same cluster = semantically similar (should hit same cache after first).
"""
QUESTIONS = [
    # ========== Cluster 1: Pay adjustments / Underpayments (6) ==========
    ("I need to submit a pay adjustment because an employee wasn't paid for additional hours. How do I do that?", "underpayments"),
    ("How do I adjust an employee's pay when there was an underpayment? I need to use PARIS.", "underpayments"),
    ("What's the procedure for submitting a payroll adjustment for hourly rate changes or additional pay?", "underpayments"),
    ("An employee's separation vacation wasn't paid. How do I submit a payroll adjustment to UPB?", "underpayments"),
    ("I need to correct a pay mistake—the employee didn't get paid for overtime. What's the process?", "underpayments"),
    ("How long does it take for a pay adjustment submitted through PARIS to be paid? When's the cutoff?", "underpayments"),

    # ========== Cluster 2: Unclaimed payroll checks (6) ==========
    ("What happens to unclaimed payroll checks? How long does UPB hold them?", "unclaimed"),
    ("An employee never picked up their paycheck. What's the procedure for handling unclaimed payroll checks?", "unclaimed"),
    ("I have unclaimed checks for active employees. Do I need to fill out the Return Payroll Checks form?", "unclaimed"),
    ("How long do I have to submit unclaimed payroll checks to UPB after payday?", "unclaimed"),
    ("What happens to uncashed checks after 6 months? Can employees still claim them?", "unclaimed"),
    ("Where do employees go to claim an unclaimed paycheck? Is it at the Payroll Service Center?", "unclaimed"),

    # ========== Cluster 3: Tip income reporting (6) ==========
    ("How do I report tip income for employees? What are the IRS requirements?", "tip"),
    ("My unit has a food service operation. When do employees need to report tips on their timesheet?", "tip"),
    ("What is the $30 threshold for tip reporting? When must employees report tips?", "tip"),
    ("How does the university handle tip income for tax withholding? What earn code do we use?", "tip"),
    ("What's the difference between a large food service operation and when employees report their own tips?", "tip"),
    ("Where do reported tips show up on the W-2? Are they in Box 1 and Box 16?", "tip"),

    # ========== Cluster 4: Employee recognition awards (6) ==========
    ("What is the policy for processing employee recognition awards? Can we give cash awards?", "awards"),
    ("How do I process an employee recognition award payment? What are the eligibility requirements?", "awards"),
    ("Are employee awards taxable? Can they be used as a substitute for salary increases?", "awards"),
    ("What does IRS Publication 525 say about employee recognition awards? I need to process one.", "awards"),
    ("Do we need to present a certificate with the award? Who generates it?", "awards"),
    ("What happens if someone misrepresents an award? Is there disciplinary action?", "awards"),

    # ========== Cluster 5: Payroll overpayments (5) ==========
    ("An employee was overpaid. How do I correct a payroll overpayment?", "overpayments"),
    ("What's the Overpayments Table and how do I use it to process an overpayment correction?", "overpayments"),
    ("Does UPB charge a service fee when we recover an overpayment? Is it charged to restricted funds?", "overpayments"),
    ("The employee is repaying the overpayment. How does UPB credit our unit's FOAPAL?", "overpayments"),
    ("Can I appeal the service fee for an overpayment recovery? What's the process?", "overpayments"),

    # ========== Cluster 6: Separation vacation and sick leave (6) ==========
    ("When an employee terminates, how do we pay out their accrued vacation and sick leave?", "separation"),
    ("What percentage of sick leave is paid at separation? Is it 50% of compensable sick leave?", "separation"),
    ("How do I process payroll separation for vacation and sick leave? What's the HRFE process?", "separation"),
    ("Does the vacation and sick leave payout go through UPB? What form do I need?", "separation"),
    ("When we process a separation, does SURS get notified? What triggers the termination report?", "separation"),
    ("The employee has multiple jobs. How is the separation vacation pay rate calculated?", "separation"),

    # ========== Cluster 7: Taxable fringe benefits (5) ==========
    ("What fringe benefits are taxable and need to be reported to UPB? Things like event tickets or housing?", "fringe"),
    ("How do I submit taxable fringe benefit payments? When is the Fringe Benefit Report due?", "fringe"),
    ("What's the difference between a net award and gross award for taxable benefits? When do we use the Gross-up Calculator?", "fringe"),
    ("What withholding rate does UPB use for taxable fringe benefits? Is it the Supplemental Rate from IRS Publication 15B?", "fringe"),
    ("Tuition benefits are taxable. How are income taxes withheld for taxable tuition?", "fringe"),

    # ========== Cluster 8: Employment-related agreements (5) ==========
    ("How do we process payments for severance or resignation agreements? What approvals are needed?", "agreements"),
    ("We have an employment-related agreement—lump sum for services. How does UPB process it?", "agreements"),
    ("Do employment agreement payments have SURS withholding? What about federal and state tax?", "agreements"),
    ("Where does the unit submit the agreement for UPB to process? Is it through PARIS?", "agreements"),
    ("What's the process when Central HR loads the Final Agreement into Web Xtender?", "agreements"),

    # ========== Cluster 9: Unit payroll contact and roles (5) ==========
    ("What are the responsibilities of a unit payroll contact? What procedures must they complete?", "unit_contact"),
    ("Our unit needs to designate a payroll contact. What does that person need to do for UPB?", "unit_contact"),
    ("Does each unit need a contingency plan if the payroll contact is on vacation?", "unit_contact"),
    ("What happens when an appointment changes and we haven't submitted the HRFE transaction yet?", "unit_contact"),
    ("Which procedures does the unit payroll contact handle—unclaimed checks, underpayments, awards?", "unit_contact"),

    # ========== Cluster 10: Timesheets and work time (6) ==========
    ("How do employees submit their work time? Is it Banner WEB Time or Department Time Entry?", "timesheets"),
    ("What's the difference between monthly and bi-weekly payroll? Who needs to report time?", "timesheets"),
    ("Do Civil Service exempt employees need to report their time? What about non-exempt?", "timesheets"),
    ("We're setting up a new unit for timesheets. What's the process with University Accounting?", "timesheets"),
    ("Can an approver approve their own time in Banner? What if they're also an hourly employee?", "timesheets"),
    ("What roles do we need in Banner for bi-weekly payroll—Superuser, Originator, Approver?", "timesheets"),

    # ========== Cluster 11: Banner and ANA setup (5) ==========
    ("How do we set up the payroll function in Banner and ANA for our unit?", "banner"),
    ("What is the Banner payroll Superuser and what do they need to configure?", "banner"),
    ("How do we set up the Time Sheet routing queue in Banner? Who does that?", "banner"),
    ("Do all users need Banner training for time entry? Where do we arrange that?", "banner"),
    ("What permissions does the unit security contact need to set for Banner and ANA?", "banner"),

    # ========== Cluster 12: Change employee job (4) ==========
    ("How do I change an employee's job? Who do I contact—university HR?", "job_change"),
    ("What's the process for submitting an employee job change to human resources?", "job_change"),
    ("We need to update an employee's job record. Is there an HRFE transaction for that?", "job_change"),
    ("Where can I find information about the HR Front End process for job changes?", "job_change"),

    # =============================================================================
    # HIGH-SIMILARITY PARAPHRASE PAIRS (same intent, different wording)
    # Each pair: [original, paraphrase]. Paraphrase should HIT in Pass 1 when it runs
    # after the original (similarity >= 0.90). Tests real-world: "same question, different words"
    # =============================================================================

    # Pair 1: Underpayment / pay adjustment
    ("How do I submit a payroll adjustment for an underpayment? What's the process?", "para_underpay"),
    ("What is the procedure to submit a pay adjustment when an employee was underpaid?", "para_underpay"),

    # Pair 2: PARIS pay adjustment
    ("I need to use PARIS to fix an underpayment. How do I do that?", "para_underpay"),
    ("How do I correct an underpayment using the PARIS system?", "para_underpay"),

    # Pair 3: Unclaimed checks - how long held
    ("How long does UPB hold unclaimed payroll checks before they're destroyed?", "para_unclaimed"),
    ("What is the holding period for unclaimed paychecks at UPB? When are they destroyed?", "para_unclaimed"),

    # Pair 4: Unclaimed checks - Return form
    ("Do I need to fill out the Return Payroll Checks form for unclaimed checks?", "para_unclaimed"),
    ("Is the Return Payroll Checks form required when we have unclaimed payroll checks?", "para_unclaimed"),

    # Pair 5: Tip reporting - IRS
    ("What are the IRS requirements for reporting tip income?", "para_tip"),
    ("How does the university comply with IRS regulations for tip income reporting?", "para_tip"),

    # Pair 6: Tip - $30 threshold
    ("When must employees report tips? Is there a $30 threshold?", "para_tip"),
    ("What is the $30 tip reporting threshold and when does it apply?", "para_tip"),

    # Pair 7: Employee awards - cash
    ("Can we give cash for employee recognition awards? What's the policy?", "para_awards"),
    ("What is the policy on cash employee recognition awards? Are they allowed?", "para_awards"),

    # Pair 8: Employee awards - taxable
    ("Are employee recognition awards taxable income?", "para_awards"),
    ("Do employee awards get taxed? Are they considered taxable?", "para_awards"),

    # Pair 9: Overpayment correction
    ("How do I correct a payroll overpayment? What's the process?", "para_overpay"),
    ("What is the procedure to fix an overpayment to an employee?", "para_overpay"),

    # Pair 10: Overpayment - service fee
    ("Does UPB charge a service fee for overpayment recovery?", "para_overpay"),
    ("Is there a service fee when we recover an overpayment from an employee?", "para_overpay"),

    # Pair 11: Separation - vacation sick payout
    ("How do we pay out vacation and sick leave when an employee terminates?", "para_separation"),
    ("What's the process for paying accrued vacation and sick leave at separation?", "para_separation"),

    # Pair 12: Separation - 50% sick leave
    ("Is 50% of sick leave paid when an employee leaves?", "para_separation"),
    ("What percentage of compensable sick leave is paid at termination?", "para_separation"),

    # Pair 13: Fringe benefits - taxable
    ("Which fringe benefits are taxable and must be reported to UPB?", "para_fringe"),
    ("What taxable fringe benefits need to be reported to payroll?", "para_fringe"),

    # Pair 14: Fringe - Fringe Benefit Report
    ("When is the Fringe Benefit Report due? How do I submit it?", "para_fringe"),
    ("What's the deadline for submitting the Fringe Benefit Report to UPB?", "para_fringe"),

    # Pair 15: Agreements - severance
    ("How do we process severance or resignation agreement payments?", "para_agreements"),
    ("What's the process for processing payments under employment-related agreements like severance?", "para_agreements"),

    # Pair 16: Unit payroll contact
    ("What does a unit payroll contact need to do? What are their responsibilities?", "para_unit"),
    ("What are the duties and procedures for the unit payroll contact?", "para_unit"),

    # Pair 17: Timesheets - WEB Time vs Department
    ("Do employees use Banner WEB Time or Department Time Entry to submit time?", "para_timesheets"),
    ("What's the difference between Banner WEB Time and Department Time Entry for submitting work hours?", "para_timesheets"),

    # Pair 18: Monthly vs bi-weekly
    ("Who needs to report time—monthly or bi-weekly employees?", "para_timesheets"),
    ("What's the difference between monthly and bi-weekly payroll for time reporting?", "para_timesheets"),

    # Pair 19: Banner setup
    ("How do we set up payroll in Banner and ANA for our unit?", "para_banner"),
    ("What's the process to set up the payroll function in Banner and ANA?", "para_banner"),

    # Pair 20: Job change - HR
    ("Who do I contact to change an employee's job? University HR?", "para_job"),
    ("How do I submit an employee job change to human resources?", "para_job"),
]
