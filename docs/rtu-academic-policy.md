# RTU B.Tech CBCS grade policy in SRMS

## Applicability and sources

SRMS supports two selectable RTU B.Tech CBCS policy labels because the published guidance differs by admission cohort:

- **2018-19 scheme:** RTU's CBCS Guidelines for Undergraduate B.Tech Engineering & Technology courses from 2018-19 onward, including the April 22, 2019 amendment to pass rules. [2018-19 guidelines (official PDF)](https://rtu.ac.in/home/wp-content/uploads/2019/04/CBCS-Guidelines-23.04.2019.pdf) and [2019 amendment (official PDF)](https://rtu.ac.in/home/wp-content/uploads/2019/04/Office-Order-The-guidelines-for-new-scheme-for-UG-B.Tech_.-course.pdf).
- **2020-21 scheme:** RTU's CBCS Guidelines for Undergraduate B.Tech courses from 2020-21 onward. [Official RTU PDF](https://rtu.ac.in/index/Adminpanel/Images/Media/27122020104617-media.pdf).

Select the policy that matches the student's admission cohort and the university rules applicable to that cohort. This software does not choose a cohort from a student's name or infer the scheme from a current semester. The grade-point table and SGPA/CGPA arithmetic are the same in these two published guidelines; their relative-mark conversion and other course scheme details differ. The 2020-21 policy is the default for newly created terms, not a claim that it applies to every RTU student.

## Grade points, SGPA, CGPA

RTU Table 10.3 (2020-21 guidelines; Table 18.3 in 2018-19 guidelines): A++ = 10, A+ = 9, A = 8.5, B+ = 8, B = 7.5, C+ = 7, C = 6.5, D+ = 6, D = 5.5, E+ = 5, E = 4, F = 0.

Semester SGPA = `sum(course credits * course grade point) / sum(registered course credits)`.

Cumulative CGPA uses the same weighted formula over courses up to the requested semester, but excludes courses graded below E (grade point below 4). RTU says SGPA/CGPA are rounded upward to two decimal places; SRMS uses decimal ceiling at two places. An F/absent course remains in the SGPA denominator with zero grade points. An incomplete entry has no point and leaves the displayed average pending. A zero-credit course contributes neither numerator nor denominator; if all included courses have zero credits, SRMS reports no numeric average.

## Relative marks and grade input

RTU 2020-21 converts absolute percentage marks to relative marks using the highest absolute mark in the course cohort and a conversion band, then rounds the converted mark to the next higher integer before applying grade thresholds. That cohort maximum is not present in an individual student's record. SRMS therefore stores raw marks separately from the **official awarded RTU grade**; it never fabricates a grade from a student's isolated absolute marks. The calculator takes the final grade as its input. Grade points are stored as a snapshot with the record.

## Backlogs and repeated appearances

The 2020-21 rules say an absent student or a student with zero marks in an external theory/practical component receives F and must appear in a subsequent back examination. For a back examinee, grade and grade point for the paper are based on the present appearance. Each semester result records its own raw marks, grade, points, scheme, and calculation snapshot.

The guidelines do not unambiguously state in the SGPA/CGPA formula how to reconcile multiple passing appearances for the same course code. SRMS therefore makes the cumulative repeat policy configurable per term: **latest appearance per course** (default, aligning the current-grade rule for back examinees) or **count every passing appearance**. The selected policy is recorded in the snapshot. Confirm the institutional interpretation before using cumulative results as an official transcript. Historical term entries are never overwritten when a later attempt is added.

## Compatibility

The original student record's five marks and its existing total/percentage/letter-grade calculation are retained exactly. They are not silently converted to RTU course grades or credits. New semester courses use the term-specific subject list and can have any count. Changes to a subject after marks are entered do not alter the stored entry snapshot. Before the new workflow writes a new result, migration 0007 copies any existing `TermResult.subject_marks` payload into `legacy_subject_marks`; the original payload remains in place and is shown as unreconciled legacy data without counting it in GPA. Do not replace it with new results until the old entries have been reconciled.
