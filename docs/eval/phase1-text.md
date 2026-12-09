# Phase 1 scores: text pipeline

Retrieval: top 5 pages, hybrid (BM25 + cosine). 15 questions: 13 answerable, 2 refusal.

| Tag | Answerable | Hit@1 | Hit@5 | MRR | Cited page | Refused | Mean ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| compare | 3 | 1/3 (33%) | 3/3 (100%) | 0.67 | 3/3 (100%) | — | 16349 |
| definition | 4 | 2/4 (50%) | 4/4 (100%) | 0.71 | 4/4 (100%) | — | 14178 |
| figure | 2 | 0/2 (0%) | 2/2 (100%) | 0.50 | 2/2 (100%) | — | 15009 |
| mechanism | 2 | 1/2 (50%) | 2/2 (100%) | 0.67 | 2/2 (100%) | — | 18855 |
| procedure | 1 | 1/1 (100%) | 1/1 (100%) | 1.00 | 1/1 (100%) | — | 8054 |
| refusal | 0 | — | — | 0.00 | — | 2/2 (100%) | 4699 |
| table | 1 | 1/1 (100%) | 1/1 (100%) | 1.00 | 1/1 (100%) | — | 16330 |

| Question | Tag | Rank | Cited pages | Refused | Latency ms |
| --- | --- | --- | --- | --- | --- |
| q01: What is a process? | definition | 1 | ostep-cpu-intro/p10, ostep-cpu-intro/p9 | no | 16136 |
| q02: What is a thread? | definition | 3 | ostep-threads-intro/p1 | no | 15120 |
| q03: What is a protocol? | definition | 1 | cn-systems-approach/p27, cn-systems-approach/p29 | no | 15302 |
| q04: What is a page table? | definition | 2 | ostep-vm-paging/p6, ostep-vm-paging/p3 | no | 10155 |
| q05: What does the operating system do to get a program running? | procedure | 1 | ostep-cpu-intro/p4 | no | 8054 |
| q06: Why does the operating system save registers when switching processes? | mechanism | 1 | ostep-cpu-intro/p8 | no | 9390 |
| q07: Which registers set the output level of a GPIO pin? | table | 1 | rp2040-datasheet/p30, rp2040-datasheet/p48, rp2040-datasheet/p51, rp2040-datasheet/p49 | no | 16330 |
| q08: What are the seven layers of the OSI model? | figure | 2 | cn-systems-approach/p32, cn-systems-approach/p33, cn-systems-approach/p34, cn-systems-approach/p109 | no | 17649 |
| q09: What transitions are possible between process states? | figure | 2 | ostep-cpu-intro/p6, cn-systems-approach/p243, cn-systems-approach/p426 | no | 12369 |
| q10: What is the difference between fork and exec? | compare | 2 | ostep-cpu-api/p6, ostep-cpu-api/p11, ostep-cpu-api/p5 | no | 16209 |
| q11: How are components connected in a series circuit versus a parallel circuit? | compare | 1 | liec-dc/p142, liec-dc/p141, liec-dc/p207 | no | 6583 |
| q12: What is the difference between TCP and UDP? | compare | 2 | cn-systems-approach/p34, cn-systems-approach/p256, cn-systems-approach/p234, cn-systems-approach/p241 | no | 26255 |
| q13: How does paging translate a virtual address into a physical address? | mechanism | 3 | ostep-vm-paging/p8, ostep-vm-paging/p4 | no | 28321 |
| q14: Who won the 2022 FIFA World Cup? | refusal | — | — | yes | 4371 |
| q15: How do I configure an STM32 timer for PWM output? | refusal | — | — | yes | 5027 |
