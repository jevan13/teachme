# TeachMe agent workflow

## Study workflow

```mermaid
flowchart TD
    request([Study request])
    route{Request type}
    classify[Classify chat message]
    tutor[Tutor answers or gives a hint]
    examiner[Examiner drafts a practice question and rubric]
    verifyQuiz{Verify the quiz}
    retry[Send feedback to the examiner]
    quiz[Save and show the verified quiz]
    marker[Mark a practice submission]
    verifyMarks{Verify the proposed marks}
    marks[Return the grade]
    exam[Generate the requested exam]
    setup[Ask for clarification or open exam setup]
    error([Show a verification error])

    request --> route
    route -->|Chat message| classify
    route -->|Direct question| tutor
    route -->|Direct practice request| examiner
    route -->|Practice submission| marker

    classify -->|Question or hint| tutor
    classify -->|Practice topic| examiner
    classify -->|Direct exam generation| exam
    classify -->|Clarification or web exam setup| setup

    examiner --> verifyQuiz
    verifyQuiz -->|Approved| quiz
    verifyQuiz -->|First rejection| retry
    retry --> examiner
    verifyQuiz -->|Second rejection| error

    marker -->|Local mark or saved result| marks
    marker -->|AI-proposed marks| verifyMarks
    verifyMarks -->|Approved| marks
    verifyMarks -->|Rejected| error
```

The web chat opens the Exams tab for exam requests. The Exams tab calls separate endpoints to generate and mark whole-subject papers locally. Chapter-filtered papers use AI for generation and marking. After two failed attempts, the workflow splits a rejected multi-question batch and checks each group separately.

## Tutor question-answering workflow

```mermaid
flowchart TD
    tutor([Tutor request])
    local{Local velocity response available?}
    prepare[Prepare or rewrite the search query]
    retrieve[Retrieve relevant passages]
    passages{Passages found?}
    answer[Generate an answer and check its cited excerpts]
    verified{Answer passes evidence checks?}
    expanded{Search already widened?}
    retry[Widen search and add chapter notes when available]
    respond([Return answer with citations])
    fallback([Suggest rephrasing or checking filters])

    tutor --> local
    local -->|Yes| respond
    local -->|No| prepare
    prepare --> retrieve
    retrieve --> passages
    passages -->|Yes| answer
    passages -->|No| fallback
    answer --> verified
    verified -->|Yes| respond
    verified -->|No| expanded
    expanded -->|No| retry
    retry --> retrieve
    expanded -->|Yes| fallback
```

Web chat turns use PostgreSQL checkpoints for the study workflow and the tutor’s question-answering workflow when it runs. PostgreSQL also stores completed conversations, verified quizzes, exam papers, and grades.

The diagrams follow the [study workflow](../teachme/study_workflow.py), [question workflow](../teachme/question_workflow.py), and [exam workflows](../teachme/exam_papers.py). Edit the Mermaid blocks in this file to update the diagrams.
