# Model danych

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

Baza danych powinna być zorganizowana wokół następujących encji. Lista pól jest minimalna; implementacja może dodać pola techniczne. Pola dodane w wersji 1.1 specyfikacji są oznaczone *(1.1)*.

## LegalAct

Reprezentuje akt prawny.

Pola:

- id;
- eli_identifier;
- title;
- short_title;
- act_type;
- journal_number;
- journal_year;
- journal_position;
- in_force (IN_FORCE, NOT_IN_FORCE, UNKNOWN) *(1.1)*;
- source_status – status aktu w źródle *(1.1)*;
- source_change_date – `changeDate` ze źródła, do synchronizacji *(1.1)*;
- corpus_priority – priorytet z manifestu *(1.1)*;
- promulgation_date;
- effective_from;
- effective_until;
- source_url;
- created_at;
- updated_at.

## LegalActVersion

Reprezentuje konkretną wersję aktu.

Pola:

- id;
- legal_act_id;
- version_identifier;
- text_kind (ORIGINAL, CONSOLIDATED, UNIFIED) *(1.1)*;
- source_eli – adres ELI dokumentu, z którego pochodzi tekst (dla tekstu jednolitego: adres obwieszczenia) *(1.1)*;
- valid_from;
- valid_until;
- publication_date;
- source_url;
- content_hash;
- raw_content;
- parser_version;
- ingestion_status;
- parse_quality (OK, DEGRADED, FAILED) *(1.1)*;
- parse_report – JSON z raportem jakości parsowania *(1.1)*;
- created_at.

Wersje historyczne muszą być zachowywane.

## LegalProvision

Reprezentuje jednostkę redakcyjną.

Pola:

- id;
- legal_act_version_id;
- logical_provision_id;
- parent_id;
- provision_type;
- number;
- ordinal;
- original_text;
- normalized_text;
- content_hash;
- start_offset;
- end_offset;
- is_repealed *(1.1)*;
- embedding – wektor pgvector, wymiar zgodny z modelem z `config/analysis.yaml` *(1.1)*.

Unikalność: (`legal_act_version_id`, `logical_provision_id`).

## LegalReference

Reprezentuje odesłanie prawne.

Pola:

- id;
- source_provision_id;
- target_act_id;
- target_provision_id;
- reference_text;
- reference_type;
- resolution_status;
- valid_from;
- valid_until.

Rodzaje odesłań:

- internal;
- external;
- dynamic;
- static;
- blanket;
- delegation.

Odesłanie może pozostać nierozwiązane, jeśli nie można jednoznacznie ustalić celu.

## LegalDefinition

Reprezentuje definicję legalną.

Pola:

- id;
- defined_term;
- definition_text;
- source_provision_id;
- scope_type;
- scope_act_id;
- scope_provision_ids – jednostki, do których definicja się odnosi, jeżeli zakres jest węższy niż akt *(1.1)*;
- term_lemma – forma podstawowa terminu do porównań *(1.1)*;
- legal_act_version_id, logical_provision_id, content_hash – wersja i jednostka, z której pochodzi definicja *(M3)*;
- definition_kind (słowniczek, „ilekroć w ustawie jest mowa”), normalized_definition, scope_description, refers_to_other_act *(M3)*;
- valid_from;
- valid_until.

Zakres definicji musi być uwzględniony w analizie.

Różne definicje tego samego terminu nie stanowią automatycznie błędu.

## LegalIssue

Reprezentuje potencjalny problem legislacyjny.

Pola:

- id;
- title;
- description;
- issue_type;
- status;
- priority_score;
- priority_class (P0–P3) *(1.1)*;
- confidence_score;
- legal_impact_score;
- scope_score;
- rights_score;
- ambiguity_score;
- likelihood_score;
- urgency_score;
- score_rationales – JSON z uzasadnieniem każdej oceny cząstkowej *(1.1)*;
- fingerprint – klucz deduplikacji (zob. AGENT_DESIGN.md) *(1.1)*;
- is_partial – analiza oparta na niepełnym stanie prawnym *(1.1)*;
- legal_as_of;
- detected_at;
- verified_at;
- first_detected_at;
- last_detected_at;
- proposed_solution;
- reviewer_summary;
- created_at;
- updated_at.

## LegalIssueEvidence

Przechowuje dowody.

Pola:

- id;
- legal_issue_id;
- legal_provision_id;
- evidence_type;
- quoted_text;
- explanation;
- source_url;
- relevance_score;
- created_at.

Dowody mogą obejmować:

- przepis źródłowy;
- przepis porównywany;
- definicję legalną;
- odesłanie;
- przepis historyczny;
- orzeczenie;
- dokument legislacyjny.

## LegalIssueReview

Przechowuje kolejne etapy weryfikacji.

Pola:

- id;
- legal_issue_id;
- review_type;
- conclusion;
- reasoning;
- supporting_arguments;
- opposing_arguments;
- model_name;
- prompt_version;
- details – pełna, zwalidowana odpowiedź modelu (np. cytaty Reviewera, dalsza weryfikacja) *(M3)*;
- created_at.

## AnalysisRun

Reprezentuje wykonanie analizy.

Pola:

- id;
- analysis_type;
- status;
- model_name;
- model_version;
- prompt_version;
- corpus_version;
- workflow_version *(1.1)*;
- parser_version *(1.1)*;
- legal_as_of *(1.1)*;
- parameters – JSON z parametrami analizy *(1.1)*;
- budget_limit_usd *(1.1)*;
- started_at;
- finished_at;
- token_usage;
- estimated_cost;
- stats – JSON z licznikami z ARCHITECTURE.md (Obserwowalność) *(1.1)*;
- error_message.

## AnalysisArtifact

Przechowuje wyniki pośrednie.

Pola:

- id;
- analysis_run_id;
- node_name – węzeł workflow, który zapisał wynik *(1.1)*;
- artifact_type;
- input_hash;
- output_json;
- created_at.

Dzięki temu można odtworzyć przebieg analizy.

## IssueStatusHistory

Historia zmian statusu problemu.

Pola:

- id;
- legal_issue_id;
- old_status;
- new_status;
- change_reason;
- changed_by (USER, REVIEWER, SYSTEM) *(1.1)*;
- changed_at.

## AICall *(M3)*

Rejestr i cache wywołań modelu (`ai_call`). Każde wywołanie czatu i embeddingów jest zapisywane od razu, w osobnej transakcji, także gdy analiza kończy się błędem.

Pola: id, analysis_run_id, kind (chat | embedding), node_name, provider, model, prompt_version, input_hash, cached, status, input_tokens, output_tokens, cost_usd, duration_ms, output_json, error, created_at.

`input_hash` to SHA-256 z providera, modelu, wersji promptu, wyrenderowanych wiadomości i temperatury. Wywołanie o tym samym `input_hash` ze statusem OK nie jest powtarzane (koszt 0). Strażnik budżetu sumuje `cost_usd` w miesiącu i w uruchomieniu.

## TextEmbedding *(M3)*

Embedding tekstu liczony raz na parę (`model_key`, `content_hash`), wspólny dla wersji aktów i analiz.

Pola: id, model_key (`<provider>/<model>`), content_hash, dim, embedding (`vector` bez stałego wymiaru), created_at.

Indeks HNSW jest częściowy, osobny dla każdego wymiaru (`WHERE dim = N`), tworzony przy pierwszym użyciu modelu. Zmiana modelu embeddingów nie wymaga migracji. Wyszukiwanie pełnotekstowe korzysta z indeksu GIN `to_tsvector('simple', normalized_text)` na `legal_provision`.

## Tabele powiązań *(1.1)*

### LegalIssueAct

Powiązanie problemu z aktami, których dotyczy (wiele do wielu).

- legal_issue_id;
- legal_act_id.

### LegalIssueRun

Powiązanie problemu z uruchomieniami analizy, w których został wykryty (wiele do wielu). Pozwala ustalić `first_detected_at` i `last_detected_at`.

- legal_issue_id;
- analysis_run_id;
- candidate_artifact_id.

## Użytkownik *(1.1)*

### User

Jedno konto właściciela (zob. [API_SPECIFICATION.md](API_SPECIFICATION.md#uwierzytelnianie)).

- id;
- username;
- password_hash (argon2);
- created_at;
- last_login_at.
