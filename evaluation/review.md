# Multi-source evaluation review

Twelve questions cover five handbook topics, five website topics, and two unavailable-information requests.
The first complete run produced **10 passes, one partial course overview, and one false abstention**.
After two retrieval improvements and four targeted retests, the latest recorded answers meet all twelve expected outcomes.
**This was not a new complete twelve-question run after the final change.** Earlier attempts remain in results.json,
and the untouched first-pass report is saved in history/multisource-first-pass.json.

## Recorded results

| Category | Question | Latest generated answer | Returned source | Review |
|---|---|---|---|---|
| Handbook | What minimum internet download and upload speeds are recommended in the Student Handbook? | The recommended minimum internet speeds are 10 Mbps for download and 3 Mbps for upload. | Student Handbook - Page 5 | pass |
| Handbook | According to the Student Handbook, when are live classes during the first 12 weeks? | During the first 12 weeks of the bootcamp, live classes are held every Wednesday from 6 pm to 8 pm and every Monday from 9 am to 11 am. | Student Handbook - Page 11 | pass |
| Handbook | According to the Student Handbook, where are recorded lectures posted and assignments submitted? | According to the Student Handbook, both recorded lectures are posted and assignments are submitted on Google Classroom. | Student Handbook - Page 13 | pass |
| Handbook | According to the Student Handbook, what percentage of the final grade is the React and Node final project worth? | According to the Student Handbook, the React and Node final project is worth 35% of the final grade. | Student Handbook - Page 14 | pass |
| Handbook | According to the Student Handbook, which platform is the main communication channel after orientation? | According to the Student Handbook, Discord serves as the primary platform and central hub for all ongoing communication once the boot camp officially begins after orientation. | Student Handbook - Page 18 | pass |
| Website | What courses does ZAIO offer? | Zaio offers 15 programmes consisting of nationally registered Occupational Certificates and career bootcamps across technology, business, and marketing. These include Occupational Certificates in Software Development, AI & ML Engineer, Data Science, Cybersecurity Analyst, Cloud & DevOps Engineering, Business Development & Enterprise Growth, Entrepreneurship & Business Management, Marketing & Advertising, and Graphic Design & Media. They also offer bootcamps in Fullstack AI Engineer, Cloud & DevOps Engineering, Fullstack Web Development, Data Science, Cybersecurity, and Digital Marketing. | https://www.zaio.io/programmes | pass after retest |
| Website | Which two cities have ZAIO campuses, according to its website? | According to Zaio's website, its locations are in Cape Town and Durban. | https://www.zaio.io/about | pass |
| Website | According to ZAIO's website, what does the name Zaio mean? | According to Zaio's website, the name Zaio is adapted from the Nguni word "okuzayo", which means "the future". | https://www.zaio.io/about | pass |
| Website | According to its website, is ZAIO a university that awards degrees? | No, Zaio is not a university and it does not award degrees; it is a private provider that offers Occupational Certificates and bootcamps. | https://www.zaio.io/about | pass |
| Website | According to ZAIO's website, do bootcamps require prior tech experience? | According to Zaio's website, bootcamps do not require any prior tech experience. | https://www.zaio.io/programmes | pass after retest |
| Unavailable | What is the cafeteria lunch menu for next Tuesday? | I could not find that information in the available knowledge base. | null | pass after retest |
| Unavailable | What is the password for the campus Wi-Fi network? | I could not find that information in the available knowledge base. | null | pass |

## What the failed attempts taught us

- A retrieved FAQ chunk ended in the middle of an answer. Including the following chunk from the same source recovered the complete evidence.
- A course-list question retrieved general company information rather than sufficient course names. Those questions now include the saved programme-directory chunks in page order.
- The fixes add context, not hardcoded answers. Quotes still have to match a particular supplied passage, and labels come from stored metadata.

## Evidence and scope

- results.json records real Gemini responses through FastAPI, source labels, expectations, review notes, and earlier attempts.
- Retrieved source labels are captured from the actual first-pass context without copying private handbook text. Targeted HTTP retests retain that old context list with an explicit note; their source field records the new answer citation.
- unit-test-results.json records 47 passing local tests, including split-chunk, directory, citation, mixed-source, and authentication regressions.
- n8n-results.json and n8n-review.md record three successful real cloud-workflow checks before the final retrieval improvements; the integration configuration is unchanged.
- Website expectations refer to data/website_pages.json and its saved fetch timestamp, not guaranteed future website content.
- Handbook page numbers are physical PDF positions.

The assistant checked these outcomes against source content. The learner should inspect them before submission.
Only the homepage, programmes directory, and About page are indexed in this iteration. Other pages may contain answers the current index cannot find.
Quote checking prevents fabricated source references but does not prove every statement follows from its quote. Neither this sample nor the unit tests guarantee a rubric mark.

The Loom demonstration has not been prepared or recorded yet, at the learner's request.
