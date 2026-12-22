# Status di avanzamento — `tinnitus-evidence-base`

**Ultimo aggiornamento:** 2026-12-22  
**Stato attuale:** Fase 1a completata (catalogo 796 trial: 395 da ClinicalTrials.gov + 401 trovati solo negli altri registri via WHO ICTRP; stima *dark trials*; Schema v0.1). Fase 1b: 17 programmi e 32 trial compilati (schema v0.3). Bozza di sintesi e pagina pubblica pronte, non riviste da un esperto. L'incrocio automatico con Europe PMC è ancora da rieseguire.

---

## 1. Strategia v1 convergente

Definita in allineamento con una seconda sessione di agente AI e approvata da Tommaso:

### Domanda guida v1
> *Perché i programmi interventistici sull'acufene falliscono nella transizione alla clinica controllata, e quali variabili di disegno (finestra temporale dall'esordio, stratificazione per sottotipo, qualità del controllo/blinding, magnitudine della risposta placebo/sham, verifica del target engagement) separano i pochi segnali replicati dai fallimenti — inclusi i trial mai pubblicati?*

### Architettura dati (`Programme` > `Trial`) e 3 livelli epistemici
Formalizzata in [schema/programme_trial_v0.1.json](schema/programme_trial_v0.1.json), poi rivista nella v0.2 (2026-12-20) e nella v0.3 adottata il 2026-12-21 ([schema/programme_trial_v0.3.json](schema/programme_trial_v0.3.json), sezione 2):
- **Unità di analisi:** `Programme` (intervento/target) che raggruppa i relativi `Trial` (es. confronto intra-programma Fase 2a vs Fase 2b/3).
- **3 livelli epistemici separati:**
  1. `level_1_extracted_facts`: metriche oggettive estratte (delta attivo e placebo/sham, `time_since_onset`, sottotipo, `control_type`, `blinding_quality`, `target_engagement_status` categoriale).
  2. `level_2_author_declared_causes`: cause dichiarate da autori/sponsor con citazione e quote testuale.
  3. `level_3_inferred_analysis`: ipotesi analitiche inferite con stato `unreviewed` / `expert_reviewed`.
- **Backward-chaining preclinico mirato (`preclinical_rationale`):** vincolato in v1 ai soli programmi farmacologici/meccanicistici della vertical slice, ancorato esclusivamente ai paper preclinici citati come razionale dagli autori del trial clinico, su 4 campi fissi (`animal_species`, `induction_model`, `behavioral_readout` [GPIAS vs operant], `timing_post_insult`).

### Fonti dei trial nella v1
- **ClinicalTrials.gov** (API v2): fatto, 395 trial.
- **WHO ICTRP** (aggrega DRKS, ChiCTR, EU CTR/CTIS, ISRCTN, CTRI, IRCT, ANZCTR e altri): **dentro la v1**, decisione di Tommaso del 2026-12-17. Scaricato lo stesso giorno: ricerca `tinnitus`, esportazione XML, 974 record.
  - ICTRP non offre un'API gratuita: il servizio web è a pagamento e il servizio di crawling è sospeso. L'esportazione si scarica a mano dal portale e si salva in `data/raw/ictrp/`.
  - Scaricare i dati significa accettare i termini WHO (accettati a nome di Tommaso): niente uso commerciale, promozionale o di marketing; citare WHO ICTRP come fonte e la data di elaborazione; non usare nome o emblema WHO. La licenza del repository dovrà essere compatibile con il divieto di uso commerciale per la parte derivata da ICTRP.

### Fuori scope per la v1 (rimandati a v2 / future work)
- **openFDA / FAERS** (segnali di farmacovigilanza/repurposing troppo rumorosi per la v1).
- **Grafo generale di tutti i meccanismi della letteratura** (punto 3 del README → v2).

---

## 2. Risultati Fase 1a — Catalogo (796 trial) e risultati non trovati

*Sezione rigenerata il 2026-12-17 da Claude: riproducibilità, filtro di pertinenza, categoria `UNKNOWN`, incrocio PubMed, aggiunta di WHO ICTRP.*

Pipeline, tutta interna al repository (vedi "Rebuilding the catalogue" nel README):
- [scripts/fetch_ctgov.py](scripts/fetch_ctgov.py) scarica i record di ClinicalTrials.gov e scrive [data/processed/fetch_manifest.json](data/processed/fetch_manifest.json).
- [scripts/import_ictrp.py](scripts/import_ictrp.py) legge l'esportazione ICTRP, toglie i dati di contatto, riconosce i trial già presenti e scrive [data/processed/ictrp_trials.csv](data/processed/ictrp_trials.csv) e [data/processed/ictrp_manifest.json](data/processed/ictrp_manifest.json).
- [scripts/crosslink_literature.py](scripts/crosslink_literature.py) cerca ogni numero di registro su PubMed ed Europe PMC e scrive [data/processed/trial_publications.csv](data/processed/trial_publications.csv).
- [scripts/build_phase1a_catalog.py](scripts/build_phase1a_catalog.py) scrive [data/processed/trials_catalog.csv](data/processed/trials_catalog.csv) e [data/processed/phase1a_summary.json](data/processed/phase1a_summary.json).
- Le regole sono in [scripts/catalog_rules.py](scripts/catalog_rules.py) e [scripts/ictrp_rules.py](scripts/ictrp_rules.py), coperte da 163 test in `tests/`.

### Da dove vengono i 796 trial

| Passo | Trial |
|---|---:|
| Record nell'esportazione ICTRP (ricerca `tinnitus`) | 974 |
| di cui interventistici | 793 |
| già nel catalogo come record ClinicalTrials.gov | 355 |
| stesso trial di un record ClinicalTrials.gov, registrato anche altrove | 29 |
| doppione di un altro record non-ClinicalTrials.gov | 8 |
| **trovati solo fuori da ClinicalTrials.gov** | **401** |
| Trial ClinicalTrials.gov (query `condition=tinnitus`, interventistici) | 395 |
| **Catalogo** | **796** |

- 40 dei 395 trial ClinicalTrials.gov non compaiono nell'esportazione ICTRP: le due ricerche non sono equivalenti, e nessuna delle due è completa da sola.
- I doppioni sono riconosciuti da numeri in comune (numero NCT, numero EudraCT, codice di protocollo dello sponsor): 18 casi. Altre 40 coppie con titolo simile sono state riviste a mano: 19 "stesso trial", 19 "trial diversi" (3 incerti, tenuti separati). Le decisioni sono in [data/curation/registry_links.csv](data/curation/registry_links.csv). **Decisioni assistite da LLM, non riviste da un esperto.**
- Restano possibili doppioni non riconosciuti quando titolo e codici sono diversi nei due registri.

### Pertinenza (`tinnitus_relevance`)

La ricerca restituisce anche trial su ototossicità, Ménière, sordità improvvisa e test diagnostici. Ogni trial ha tre segnali automatici (condizione, titolo, outcome primario): con tutti e tre è `core`, con nessuno è `out_of_scope`, gli altri sono stati rivisti a mano. Le 210 decisioni manuali, con motivazione, sono in [data/curation/relevance_overrides.csv](data/curation/relevance_overrides.csv). **Decisioni assistite da LLM, non riviste da un esperto.**

| Categoria | ClinicalTrials.gov | Solo altri registri | Totale | Significato |
|---|---:|---:|---:|---|
| `core` | 337 | 354 | **691** | L'intervento è pensato per trattare o prevenire l'acufene |
| `related` | 26 | 24 | **50** | Pazienti con acufene o acufene tra più bersagli, ma non è un trial di trattamento dell'acufene |
| `out_of_scope` | 32 | 23 | **55** | L'acufene non è l'indicazione trattata |

Tra i `core`, 10 riguardano l'acufene pulsatile (9 + 1), marcati `is_pulsatile` ed esclusi dalla *vertical slice*.

### Risultati pubblici non trovati — trial `core` di ClinicalTrials.gov

| Gruppo | Trial | Risultati sul registro | Paper collegato sul registro | Risultati su un altro registro | Paper su PubMed per numero di registro | **Niente trovato** |
|---|---:|---:|---:|---:|---:|---:|
| Conclusi (`COMPLETED` + `TERMINATED`) | **210** | 50 | 54 | 2 | 1 | **103 (49,0%)** |
| `UNKNOWN` con data di completamento passata | **51** | 0 | 12 | 0 | 0 | **39 (76,5%)** |

### Risultati pubblici non trovati — trial `core` trovati solo negli altri registri (354)

ICTRP dice solo "recruiting" o "not recruiting": non distingue un trial concluso da uno mai partito. Per questo i gruppi sono diversi.

| Gruppo | Trial | Risultati su un registro | Paper su PubMed per numero di registro | **Niente trovato** |
|---|---:|---:|---:|---:|
| Conclusi (data di fine passata o risultati pubblicati sul registro) | **77** | 33 | 2 | **42 (54,5%)** |
| Non in reclutamento, arruolamento iniziato da 5 anni o più | **85** | 2 | 10 | **73 (85,9%)** |
| Non in reclutamento, arruolamento più recente o data mancante | 101 | — | — | non valutato |
| In reclutamento | 91 | — | — | non applicabile |

> **Come leggere questi numeri:** "niente trovato" è un **limite superiore**, non una stima dei trial non pubblicati.
> - La ricerca su PubMed trova solo i paper che citano il numero di registro; molti non lo citano.
> - Europe PMC (ricerca nel testo completo) ha risposto per 15 numeri su 833 il 2026-12-17 e poi ha dato HTTP 503: **non è incluso** e va rieseguito.
> - Il campo "risultati" di ICTRP non è affidabile: alcuni registri lo mettono a "Yes" senza risultati. Qui contano solo una data di pubblicazione dei risultati o un riassunto scritto. I risultati pubblicati su EU CTR spesso non arrivano a ICTRP.
> - Il primo gruppo della seconda tabella contiene per costruzione i trial con risultati, quindi la sua percentuale non è confrontabile con quella di ClinicalTrials.gov.
> - Serve la verifica per titolo, sponsor e intervento prevista in Fase 1b.

### Regola per la *vertical slice* (Fase 1b)

Solo trial `core`, non pulsatili.

Da ClinicalTrials.gov:
1. **Trial `DRUG` di `PHASE2`/`PHASE3` conclusi o terminati: 26**, più 2 in stato `UNKNOWN` con data passata. Per 13 i risultati si trovano in automatico. Gli altri 13 sono stati verificati a mano il 2026-12-17 (vedi sotto).
2. **Trial `DEVICE` randomizzati e in cieco conclusi o terminati: 48**, più 19 in stato `UNKNOWN` con data passata.

Dagli altri registri (ICTRP non ha il tipo di intervento in forma strutturata, quindi qui conta solo la fase):
3. **Trial di fase 2/3: 95**, di cui 11 conclusi e 24 non in reclutamento con arruolamento iniziato da 5 anni o più. Di questi 35, **31** non hanno risultati trovati. Contengono programmi invisibili da ClinicalTrials.gov: KRP-209 (2 trial di fase II, Kyorin, Giappone), un farmaco a base di PUFA (IBSA, Italia), e trial iraniani su gabapentin, coenzima Q10, sertralina con melatonina, fluvoxamina, ondansetron, carbamazepina, alprazolam. L'etichetta di fase è usata anche per trattamenti non farmacologici (per esempio trial ayurvedici su CTRI): va controllata a mano.

### Verifica a mano dei 13 trial farmacologici senza risultati trovati in automatico

Fatta il 2026-12-17 cercando per farmaco, sponsor e titolo su PubMed e sul registro europeo (EU CTR). Dettaglio trial per trial, con fonte e criterio di abbinamento, in [data/curation/results_checks.csv](data/curation/results_checks.csv). **Verifica assistita da LLM, non rivista da un esperto.**

| Esito | Trial | Quali |
|---|---:|---|
| Paper pubblicato che non cita il numero di registro | **5** | AM-101 fase II (2 trial), vardenafil, sulodexide, gabapentin |
| Risultati solo sul registro europeo, nessun paper trovato | **6** | Neramexane fase III (4 trial Merz, sinossi allegata nel 2016, 5–7 anni dopo la fine); AM-101 TACTT3 e AMPACT2 (tabelle complete, 2019) |
| Niente trovato, trial concluso da meno di un anno | **2** | tossina botulinica (fine 2025-12), gomma alla nicotina (fine 2026-08) |
| Niente trovato, trial concluso da più di un anno | **0** | — |

- **Nessuno dei 26 trial è senza risultati pubblici da più di un anno.** Il "13 su 26" automatico era dovuto al metodo: paper che non citano il numero NCT e risultati su EU CTR che ICTRP non riporta.
- **Il problema vero è un altro:** i sei trial più grandi (Neramexane fase III: tre trial controllati con 1.266 pazienti arruolati più l'estensione in aperto con 821; AM-101 TACTT3 con 893 e AMPACT2 con 487, secondo ClinicalTrials.gov) non hanno un paper. I risultati esistono solo come sinossi o tabelle di registro, pubblicate anni dopo.
- **Neramexane: i tre trial controllati non hanno raggiunto l'endpoint primario** (variazione del punteggio TBF-12 a fine trattamento). Lette le quattro sinossi Merz allegate su EU CTR il 2026-12-17; esito nella colonna `primary_endpoint` di `results_checks.csv`.
  - 3001 (411 randomizzati): differenza −0,5 punti, p = 0,1997. Significativi solo il co-primario per l'FDA (fastidio, p = 0,0160), chi ha completato il trattamento (p = 0,0369) e il sottogruppo donne, non pre-specificato. Abbandoni 28,4% con neramexane contro 16,3% con placebo.
  - 3002 (406 randomizzati): protocollo modificato dopo il 3001 per testare prima le donne. Differenza 0,0 punti, p = 0,9817. L'effetto nelle donne non si è replicato.
  - 3003 (455 randomizzati): test gerarchico a partire dai pazienti con acufene da ipoacusia improvvisa (75 pazienti), p = 0,7693; anche gli altri passaggi p > 0,7.
  - 3004 (estensione in aperto, 820 entrati, 375 completati): interrotto dallo sponsor dopo i risultati dei tre trial; efficacia non riportata nella sinossi.
  - Le sinossi dicono che al momento del report i risultati non erano pubblicati; nessun paper trovato su PubMed.
- **AM-101 TACTT3: endpoint primario di efficacia non raggiunto.** Lette le tabelle su EU CTR il 2026-12-17 (741 randomizzati). Strato A (acufene da non più di 3 mesi), miglioramento del punteggio TFI al giorno 84: 10,95 con AM-101 contro 12,44 con placebo, p = 0,42. Strato B (da più di 3 a 12 mesi, esplorativo): p = 0,43.
  - L'endpoint è cambiato in corsa: il 2016-09-28, a trial ancora in cieco, il TFI è passato da secondario chiave a primario alternativo dopo i risultati del trial gemello TACTT2. La pagina non riporta il risultato dell'altro endpoint primario (questionario sul volume, TLQ) né endpoint secondari.
- **Esito sull'endpoint primario degli altri 6 trial verificati** (letti gli abstract e le pagine EU CTR il 2026-12-18):
  - AM-101 fase II TACTT0 (248 pazienti): non raggiunto (livello minimo di mascheramento). Effetto solo su misure secondarie riferite dal paziente, in un sottogruppo.
  - AM-101 fase II TACTT1 (85 randomizzati): non raggiunto (volume percepito a 90 giorni, p = 0,084).
  - AM-101 AMPACT2 (estensione in aperto, 485 trattati): endpoint primari solo di sicurezza.
  - Vardenafil (42 pazienti): non raggiunto (punteggio totale Tinnitus Questionnaire).
  - Sulodexide (124 pazienti, un solo centro): raggiunto (THI, P = 0,03). L'abstract non riporta l'entità dell'effetto.
  - Gabapentin (39 pazienti, non randomizzato, singolo cieco): incerto. Il registro elenca tre misure primarie senza indicarne una; l'abstract riporta un effetto solo sul fastidio nel gruppo con trauma acustico (P = 0,05).
- **Riepilogo degli 11 trial con risultati verificati a mano:** 7 non raggiunto, 1 raggiunto, 1 incerto, 1 solo sicurezza, 1 efficacia non analizzata. Per i 5 paper l'esito viene dall'abstract, non dal testo completo. Il quadro completo dei 26 trial è nella sezione qui sotto.
- Tre record EU CTR collegati a questi trial (TACTT3, TACTT1, Neramexane 3003) mancano nell'esportazione ICTRP: per i trial europei conviene interrogare EU CTR direttamente.
- Questa verifica non dice nulla sugli altri gruppi (dispositivi, `UNKNOWN`, altri registri), dove la quota "niente trovato" resta un limite superiore.

### Esito sull'endpoint primario dei 26 trial farmacologici di fase 2/3

Registrato il 2026-12-20 anche per i 13 trial con risultati trovati in automatico, leggendo i risultati pubblicati su ClinicalTrials.gov e gli abstract. Colonna `primary_endpoint` di [data/curation/results_checks.csv](data/curation/results_checks.csv), riportata nel catalogo come `results_check_primary_endpoint`. **Lettura assistita da LLM, non rivista da un esperto.**

| Esito (`primary_endpoint`) | Trial | Quali |
|---|---:|---|
| Non raggiunto (`not_met`) | **14** | Neramexane (fase II e 3 di fase III), AM-101 (TACTT0, TACTT1, TACTT2, TACTT3), OTO-313 fase 2, AUT00063, vestipitant, gabapentin (Piccirillo), zinco, vardenafil |
| Raggiunto (`met`) | **1** | sulodexide (un solo centro) |
| Misto (`mixed`) | **1** | BGG492: un endpoint primario su due |
| Incerto (`unclear`) | **1** | gabapentin (Bauer): nessun endpoint primario unico |
| Solo sicurezza (`safety_only`) | **4** | AMPACT1, AMPACT2, OTO-313 fase 1/2, brexanolone |
| Solo meccanismo (`mechanism_only`) | **1** | ketamina (spettroscopia) |
| Efficacia non analizzata (`not_analysed`) | **2** | Neramexane estensione in aperto, ossitocina (interrotto, nessun dato raccolto) |
| Non registrato (nessun risultato) | **2** | tossina botulinica, gomma alla nicotina |

- **Dei 17 trial con un endpoint primario di efficacia e un risultato, 14 non l'hanno raggiunto.** Uno solo l'ha raggiunto (sulodexide).
- **Schema ricorrente:** un segnale su misure secondarie o in un sottogruppo in fase II, non confermato dopo. Neramexane fase II (p = 0,098) è stato seguito da tre trial di fase III negativi. AM-101 TACTT0 (effetto solo su misure secondarie) da TACTT2 e TACTT3 negativi. OTO-313 fase 1/2 (analisi ad hoc, 6 su 14 contro 2 su 16) da una fase 2 negativa (20 su 77 contro 27 su 76, p = 0,385).
- **Risposta al placebo alta:** citata come causa nella sinossi Neramexane 3002 e nel paper OTO-313 fase 2.
- **Tre paper trovati solo a mano** per trial che il metodo automatico dava già come "con risultati": OTO-313 fase 2 (PMID 37341760), OTO-313 fase 1/2 (PMID 34629442), vestipitant (PMID 21646935). Nessuno è collegato dal record di registro.
- I risultati di ClinicalTrials.gov letti per questa verifica sono in `data/raw/ctgov_results/` (non committati): lo scarico principale non include la sezione dei risultati.

### I 26 trial raggruppati in 15 programmi

Fatto il 2026-12-20. Un programma è un intervento con il suo sviluppatore (campi di [schema/programme_trial_v0.1.json](schema/programme_trial_v0.1.json): `programme_id`, `name`, `modality`, `mechanism_or_target`, `lead_developers`, `programme_status`). I programmi sono in [data/curation/programmes.csv](data/curation/programmes.csv), l'assegnazione dei trial in [data/curation/programme_trials.csv](data/curation/programme_trials.csv); il catalogo ha la colonna `programme_id`. **Raggruppamento assistito da LLM, non rivisto da un esperto.**

| Programma | Sviluppatore | Trial | Arruolati | Esito sull'endpoint primario |
|---|---|---:|---:|---|
| `neramexane` | Merz | 5 | 2.518 | 4 non raggiunto, 1 efficacia non analizzata |
| `am-101-esketamine` | Auris Medical | 6 | 2.313 | 4 non raggiunto, 2 solo sicurezza |
| `oto-313-gacyclidine` | Otonomy | 2 | 196 | 1 non raggiunto, 1 solo sicurezza |
| `gabapentin` | due università, indipendenti | 2 | 200 | 1 non raggiunto, 1 incerto |
| `aut00063` | Autifony | 1 | 91 | non raggiunto (interrotto per futilità) |
| `bgg492-selurampanel` | Novartis | 1 | 96 | misto |
| `vestipitant` | GlaxoSmithKline | 1 | 26 | non raggiunto |
| `vardenafil` | Bayer, Charité | 1 | 43 | non raggiunto |
| `zinc` | University of Iowa | 1 | 116 | non raggiunto |
| `sulodexide` | Saint Joseph University, Beirut | 1 | 126 | raggiunto |
| `oxytocin-nasal` | NYU Langone | 1 | 33 | efficacia non analizzata |
| `ketamine-iv` | New York State Psychiatric Institute | 1 | 42 | solo meccanismo |
| `brexanolone` | Sage, Supernus | 1 | 10 | solo sicurezza |
| `incobotulinumtoxin-a` | University of Minnesota | 1 | 41 | nessun risultato ancora |
| `nicotine-gum` | San Diego State University | 1 | 29 | nessun risultato ancora |

- **Due programmi pesano più di tutti gli altri insieme:** Neramexane e AM-101 hanno 11 trial su 26. Senza contare le estensioni in aperto, che riarruolano gli stessi pazienti, hanno 3.263 arruolati su 4.312 (76%). Gli arruolati sono quelli dichiarati su ClinicalTrials.gov.
- **Solo tre programmi hanno più di un trial dello stesso sviluppatore** (Neramexane, AM-101, OTO-313). In tutti e tre il trial successivo non ha confermato il segnale del precedente. Gli altri dodici sono un solo trial, o due trial indipendenti (gabapentin).
- **Tre programmi su quindici puntano al recettore NMDA** (AM-101, OTO-313, ketamina), con vie di somministrazione diverse; anche il neramexane lo blocca.
- **`programme_status` è registrato per Neramexane** (`DISCONTINUED_EFFICACY`, dalla sinossi Merz) **e per brexanolone** (`DISCONTINUED_OTHER`, dal testo completo del paper, aggiunto il 2026-12-21). Per gli altri serve una dichiarazione dello sponsor, non ancora cercata: i comunicati stampa non sono stati letti.
- **Meccanismo:** per 12 programmi viene dall'abstract o dal record di registro; per 3 (OTO-313, sulodexide, gomma alla nicotina) è conoscenza generale non verificata su una fonte letta. La colonna `mechanism_source` lo dice riga per riga.
- **Trial dello stesso farmaco non ancora assegnati:** 13 record del catalogo fuori dai 26 (per esempio altri 4 trial sul gabapentin, 3 sullo zinco, uno studio di sicurezza AM-101). Sono elencati nella colonna `note` dei programmi.
- I campi per trial dello schema sono compilati per tutti i 17 programmi dell'elenco (32 trial): i 15 farmacologici (26 trial) e 2 programmi di dispositivi aggiunti dopo (6 trial). Sezioni qui sotto.

### Programmi pilota compilati secondo lo schema

Fatto il 2026-12-20 per `neramexane` (5 trial) e `am-101-esketamine` (6 trial): [data/programmes/neramexane.json](data/programmes/neramexane.json) e [data/programmes/am-101-esketamine.json](data/programmes/am-101-esketamine.json). Compilati prima con lo schema v0.1, poi riscritti con la v0.2 e con la v0.3 (sezioni più sotto); i record sono validi rispetto a [schema/programme_trial_v0.3.json](schema/programme_trial_v0.3.json) (controllo nei test). **Compilazione assistita da LLM, non rivista da un esperto.**

- **Livello 1 (fatti):** fase, stato, arruolati, tempo dall'esordio, controllo, cieco, endpoint primario con valori per braccio e p. Fonti: sinossi Merz, tabelle EU CTR, risultati ClinicalTrials.gov, abstract.
- **Livello 2 (cause dichiarate):** 13 citazioni testuali con fonte, ognuna verificata sul testo di origine. Per 3 trial (TACTT3 e le due estensioni AM-101) le fonti lette non dichiarano alcuna causa.
- **Livello 3 (ipotesi):** tutte `unreviewed`. Sono inferenze mie, da far rivedere.
- **In nessuno degli 11 trial risulta misurata l'azione sul bersaglio (*target engagement*)** nelle fonti lette: 5 trial hanno misurato solo l'esposizione (livelli plasmatici: Neramexane 3001–3004 e TACTT1), per gli altri 6 le fonti lette non ne parlano. Nessun testo completo è stato letto. Per questo, nei trial negativi, "il farmaco non ha agito sul bersaglio" e "il bersaglio non conta" non si possono distinguere: è l'ipotesi registrata per 3001, 3002, 3003, TACTT2 e TACTT3.
- **Tempo dall'esordio e sottotipo non spiegano i fallimenti di AM-101:** TACTT2 e TACTT3 selezionavano già acufene acuto (fino a 3 mesi) con causa cocleare documentata.
- **Risposta al placebo:** dichiarata come causa solo per Neramexane 3002. In TACTT3 il gruppo placebo è migliorato di 12 punti TFI nello strato principale.
- **Non compilato:** `preclinical_rationale` (servono i paper preclinici citati nel testo completo) e `programme_status` di AM-101 (serve una dichiarazione dello sponsor).
- **Citazioni brevi:** al massimo 14 parole ciascuna (regola nei test), perché le fonti sono protette da diritto d'autore e le sinossi Merz vietano l'uso commerciale.

**Limiti dello schema v0.1 emersi dai pilota** (risolti dalla v0.2, sezione qui sotto):
1. `sources.type` non ha un valore per gli altri registri: 8 trial su 11 hanno una fonte su EU CTR.
2. `reporting_status` non ha un valore per "risultati solo su un altro registro": vale per 6 trial su 11.
3. `nct_id` ammette solo numeri NCT: i 401 trial presenti solo negli altri registri non sono rappresentabili.
4. `primary_endpoint` ha una sola coppia di bracci: non esprime più dosi, endpoint co-primari o test gerarchici, e non definisce segno e unità dei valori.
5. `population_time_since_onset.category` non definisce le soglie. Ho usato: fino a 3 mesi acuto, da più di 3 a 12 subacuto, oltre 12 cronico.
6. `subtype_stratification` non distingue una popolazione selezionata per sottotipo da un'analisi stratificata, né gli strati per tempo o sesso da quelli per sottotipo.
7. `target_engagement_status` non distingue l'esposizione (livelli plasmatici) dall'azione sul bersaglio.
8. `hypotheses` non ha un valore per "segnale di fase II non replicato" né per "endpoint psicoacustico contro endpoint riferito dal paziente".

### Schema v0.2 adottato

Adottato il 2026-12-20 per i programmi farmacologici: [schema/programme_trial_v0.2.json](schema/programme_trial_v0.2.json), con l'elenco delle modifiche e il motivo di ognuna in [schema/programme_trial_v0.2_changes.md](schema/programme_trial_v0.2_changes.md). Lo schema v0.1 resta nel repository come riferimento; nessun record lo segue più. La proposta è stata rivista dalla sessione Antigravity, che ha chiesto tre aggiunte per l'analisi tra programmi; non è rivista da un esperto.

- **Risolve gli 8 limiti qui sopra.** Quattro modifiche sono aggiunte (fonti, soglie del tempo dall'esordio, *target engagement*, ipotesi). Quattro cambiano la struttura: `trial_id` al posto di `nct_id`, `primary_endpoints` come lista, `results_reported_in` come lista, `stratification` separata da `subtype_required`.
- **Aggiunte emerse riscrivendo i record:** ruolo del trial e legame tra estensione e trial di origine (evita di contare due volte gli arruolati), tipo del numero di arruolati, nota quando le fonti non dichiarano cause, ipotesi "non è un trial di efficacia", rifiuto dei campi sconosciuti (resta il prefisso `x_`).
- **Aggiunte dalla revisione di Antigravity:** `arm_role` su ogni braccio (attivo, controllo, altro); `favours_active` su ogni confronto, cioè la direzione della stima e non la significatività; `dispersion` (deviazione standard o intervallo di confidenza) dove le fonti la danno, 12 valori su 38.
- **Cosa si vede ora e prima no:** 7 trial su 11 hanno più di un endpoint primario; 2 hanno cambiato l'endpoint o il test confermativo a trial avviato (Neramexane 3002, TACTT3); Neramexane 3001 ha raggiunto l'endpoint co-primario per la FDA (p = 0,0160) e mancato quello primario, e servivano entrambi; in 12 confronti su 21 la stima è a favore del trattamento, ma in 9 di questi 12 p è sopra 0,05.
- **Ancora aperto:** soglie acuto/subacuto/cronico (tenute come convenzione iniziale, serve un esperto; i limiti in mesi sono salvati); dispositivi, trattamenti comportamentali e procedure, non ancora provati con lo schema.

### Altri tre programmi compilati con lo schema v0.2

Fatto il 2026-12-20: [oto-313-gacyclidine.json](data/programmes/oto-313-gacyclidine.json) (2 trial), [aut00063.json](data/programmes/aut00063.json) (1 trial), [bgg492-selurampanel.json](data/programmes/bgg492-selurampanel.json) (1 trial). Fonti: risultati ClinicalTrials.gov per i due trial OTO-313, abstract PubMed per tutti. Nessun testo completo letto. **Compilazione assistita da LLM, non rivista da un esperto.** Le 7 citazioni sono verificate sugli abstract.

- **OTO-313, fase 2:** i responder sul TFI sono stati meno con il farmaco (20 su 77) che con il placebo (27 su 76), p = 0,385. Gli autori indicano l'alta risposta al placebo, ma la stima è a sfavore del farmaco: la risposta al placebo non basta a spiegare il risultato.
- **OTO-313, fase 1/2:** gli endpoint primari sono di sicurezza. Il segnale di efficacia veniva da un'analisi dei responder definita a posteriori su 30 partecipanti (6 su 14 contro 2 su 16); la fase 2 ha usato la stessa definizione e non l'ha confermato.
- **OTO-313, durata dell'acufene:** 1–6 mesi nella fase 1/2, 2–12 mesi nella fase 2. Gli autori riportano un vantaggio numerico, non significativo, nello strato 2–6 mesi.
- **AUT00063 (QUIET-1):** interrotto per futilità secondo il paper; il registro lo dà come completato. L'esposizione al farmaco era nell'intervallo atteso, l'azione sul bersaglio non è stata misurata. Gli autori mettono in dubbio che il modello animale predica l'effetto nell'uomo.
- **BGG492:** i due endpoint primari divergono: più responder sul TBF-12 con il farmaco (26,7% contro 14%, p = 0,064, criterio di *proof of concept* raggiunto secondo gli autori), nessuna differenza sul volume (26,7% contro 27,6%, p = 0,848). Il registro indicava la variazione del punteggio, l'abstract riporta i responder. Capogiri nel 50% dei partecipanti alla dose più alta contro il 9,6% con placebo, in un disegno crossover: possibile perdita del cieco (ipotesi mia).
- **Tre programmi su NMDA senza effetto confermato:** Neramexane, AM-101, OTO-313.
- **Limiti dello schema v0.2 emersi** (candidati per una v0.3): manca un campo per il disegno crossover (messo in `x_design`); tra le cause dichiarate manca una categoria per i dubbi sul modello animale (registrata come `OTHER`).

### Schema v0.2 provato su due programmi di dispositivi

Fatto il 2026-12-20: [lenire-bimodal.json](data/programmes/lenire-bimodal.json) (4 trial: pilota MuteButton, TENT-A1, TENT-A2, TENT-A3) e [michigan-bisensory.json](data/programmes/michigan-bisensory.json) (2 trial crossover). I due programmi e i 6 trial sono aggiunti a `programmes.csv`, `programme_trials.csv` e `results_checks.csv`; i conteggi della fetta farmacologica non cambiano. Fonti: abstract per tutti, risultati ClinicalTrials.gov per i due trial Michigan, testo completo su PubMed Central per 4 paper, cercato per disegno, endpoint primario e limiti e non letto per intero. **Compilazione assistita da LLM, non rivista da un esperto.** Le 5 citazioni sono verificate sui testi.

Esito sull'endpoint primario dei 6 trial: 2 raggiunto, 3 misto, 1 non chiaro.

- **Lenire: nessun trial ha un controllo inerte o sham.** Lo sponsor dichiara che uno sham non è possibile perché gli stimoli si percepiscono. In TENT-A1 e TENT-A2 tutti i bracci ricevono un'impostazione attiva e l'endpoint primario è il miglioramento dentro ciascun braccio: raggiunto come definito, ma non separabile da risposta al placebo, decorso naturale e regressione verso la media.
- **TENT-A3 (lo studio usato per l'approvazione FDA del 2023-03-06):** gruppo unico, senza cieco, 6 settimane di solo suono e poi 6 di suono più lingua, sempre in quest'ordine. Nella coorte intera i responder sono stati meno nella fase bimodale (43,3%) che nella fase di solo suono (63,3%). Il risultato positivo (58,6% contro 43,2%, p = 0,022) è nei partecipanti ancora a 38 punti o più di THI alla visita intermedia, con soglia scelta su dati di una clinica.
- **Registro di TENT-A3:** la scheda ClinicalTrials.gov descrive il confronto tra le due fasi su tutti i partecipanti, cioè l'analisi che non è a favore del trattamento, e non nomina l'analisi per gravità. Scheda come scaricata; la sua cronologia non è stata letta.
- **Ipotesi mia su TENT-A3, da far rivedere:** quel sottogruppo è selezionato sull'esito della prima fase. Esclude chi è migliorato di più con il solo suono, quindi abbassa per costruzione il tasso della fase 1 (43,2% contro 63,3% nella coorte intera) e favorisce la fase 2.
- **Michigan: i due trial hanno uno sham** (stesso suono senza stimolo elettrico) e i partecipanti hanno detto di non distinguerlo. Il pilota (20 partecipanti) è positivo su entrambi gli endpoint primari.
- **Michigan, secondo trial (99 randomizzati):** per l'effetto di trascinamento è stato analizzato solo il primo periodo, quindi il crossover è diventato un confronto tra due gruppi. TFI a 6 settimane: differenza −4,3 punti, P < 0,001. Volume a 6 settimane: P = 0,08 nella popolazione *intention to treat*, P = 0,001 a 12 settimane. Il registro elenca il THI come terzo esito primario, il paper lo riporta come secondario. 26 ritiri. Registrato come misto: è una mia scelta prudente, gli autori lo presentano come positivo.
- **Entrambi i trial Michigan vengono dal laboratorio che ha sviluppato il dispositivo**, in un solo centro; nel catalogo non c'è una replica indipendente.
- **Primo `preclinical_rationale` compilato:** l'esperimento sulla cavia riportato nello stesso paper del pilota Michigan (trauma da rumore, lettura comportamentale GPIAS).
- **Non assegnati:** tre studi sul dispositivo Lenire dell'Università del Minnesota (NCT05518682, NCT07092033, NCT07158034).

**Cosa regge dello schema v0.2 sui dispositivi:** identificativi e fonti con profondità di lettura, arruolati, endpoint primari multipli con i periodi del crossover come bracci, ruolo dei bracci, dispersione, direzione della stima, sedi dei risultati, razionale preclinico.

**Cosa manca** (messo in 9 campi `x_`; candidati per una v0.3):
1. `control_type` non ha un valore per "tutti i bracci attivi con impostazioni diverse" né per "stessi partecipanti in ordine fisso": vale per 3 trial su 6, registrati come `ACTIVE_CONTROL`.
2. I test dentro un braccio (prima contro dopo) non si possono esprimere: `comparisons` richiede due bracci. Sono l'endpoint primario di 3 trial su 6.
3. Manca il disegno dello studio (crossover, sequenza fissa); già emerso con BGG492.
4. Mancano descrizione dello sham, verifica del cieco, durata e dose del trattamento, aderenza, impostazioni del dispositivo.
5. `blinding_quality` non distingue chi non sa quale braccio riceve ma sa di ricevere un trattamento attivo.
6. `hypotheses` è scritta per i fallimenti: per i risultati positivi mancano le minacce alla validità (nessun controllo inerte, selezione sull'esito, ordine fisso).
7. La categoria del tempo dall'esordio è `MIXED` in 5 trial su 6 e quindi non informa; informano solo i limiti in mesi.
8. `phase` è `NA` per tutti i trial di dispositivi.




---

### Schema v0.3 adottato

Adottato il 2026-12-21 su decisione di Tommaso, così come proposto: [schema/programme_trial_v0.3.json](schema/programme_trial_v0.3.json), con l'elenco delle modifiche e delle decisioni prese in [schema/programme_trial_v0.3_changes.md](schema/programme_trial_v0.3_changes.md). I 7 record in `data/programmes/` (21 trial) sono riscritti con la v0.3 e non hanno più campi `x_`. Gli schemi v0.1 e v0.2 restano nel repository come riferimento; nessun record li segue più. Controlli in `tests/test_programme_records.py`. Non rivisto dalla sessione Antigravity né da un esperto.

- **Risponde ai 10 limiti** della v0.2 (8 sui dispositivi, 2 sui farmaci).
- **Solo aggiunte:** 10 campi facoltativi e 4 valori nuovi; niente è tolto o rinominato, quindi un record v0.2 è valido cambiando solo la versione.
- **Campi nuovi:** disegno dello studio, descrizione del controllo, dettaglio del cieco, somministrazione del trattamento, stadio di sviluppo per i trial senza fase, categorie di esordio ammesse, test dentro un braccio, base del verdetto sull'endpoint, confronto con il registro, minacce alla validità.
- **Un'aggiunta oltre i 10 limiti:** il confronto tra endpoint riportato e endpoint registrato. Fatto per 35 endpoint su 36: 24 uguali, 5 con definizione diversa, 6 con ruolo diverso; uno non è confrontabile dall'abstract. In 9 trial su 21 almeno un endpoint primario è riportato in modo diverso dalla scheda di registro (6 farmacologici su 15, 3 di dispositivi su 6).
- **Campi nuovi compilati anche per i 15 trial farmacologici** (2026-12-21), dalle fonti già lette: schede di registro, pagine EU, sinossi Merz, abstract. Minacce alla validità valutate per tutti i 21 trial; 4 non ne hanno tra quelle elencate. Abbandoni elevati (oltre il 20%, soglia di lavoro fuori schema) in 3 trial di neramexane: 22%, 31% e 54%.
- **Cosa manca ancora:** se il cieco abbia tenuto non è noto per 12 trial su 21, perché nessuna fonte letta lo riporta; per i 3 trial letti solo dall'abstract (QUIET-1, BGG492, neramexane fase II) abbandoni e centri non sono valutabili; manca un valore per gli effetti collaterali che possono rivelare il trattamento (BGG492 usa `OTHER`).
- **Decisioni prese all'adozione:** il vecchio campo `category` del tempo dall'esordio resta nella v0.3 e va tolto nella versione successiva; le minacce alla validità non hanno soglie (sono un giudizio di chi compila, livello 3); il confronto con il registro vale sulla scheda come scaricata, senza cronologia.
- **Ancora aperto:** un ruolo per ogni citazione di livello 2; trattamenti comportamentali, procedure e dispositivi solo sonori non sono stati provati; le soglie del tempo dall'esordio vanno confermate da un esperto.

### Gli altri 10 programmi farmacologici compilati con lo schema v0.3

Fatto il 2026-12-21: `vestipitant`, `gabapentin` (2 trial), `vardenafil`, `sulodexide`, `zinc`, `oxytocin-nasal`, `ketamine-iv`, `brexanolone`, `incobotulinumtoxin-a`, `nicotine-gum`, in `data/programmes/`. Sono 10 programmi e 11 trial: il gabapentin ha due trial indipendenti. Ora tutti i 17 programmi dell'elenco hanno un record (32 trial, 48 endpoint primari). Fonti: schede ClinicalTrials.gov per tutti; risultati di registro per zinco, ossitocina, ketamina e brexanolone; abstract PubMed per 7 trial; testo completo su PubMed Central per vardenafil e brexanolone. **Compilazione assistita da LLM, non rivista da un esperto.** Le 12 citazioni sono verificate sui testi.

- **Vardenafil (testo completo):** variazione del punteggio TQ +2,0 con il farmaco (peggioramento) contro −1,7 con placebo, p = 0,29, 21 per braccio. La stima è a sfavore del farmaco. Gli autori indicano quattro cause possibili: meccanismo, acufene già cronico, sottotipo non diagnosticabile, concentrazione insufficiente nell'orecchio interno. Il testo non dice se il cieco abbia tenuto.
- **Gabapentin, Washington University:** 11,3 contro 11,0 punti THI, p = 0,91, intervallo di confidenza da −5,5 a 6,2. È un negativo abbastanza netto; il braccio placebo è cambiato di 11 punti.
- **Gabapentin, Southern Illinois:** gruppo unico, serie di dosi nello stesso ordine per tutti, singolo cieco. L'effetto sul volume è in un sottogruppo formato in base alla risposta (ipotesi mia: non separabile dalla variabilità ordinaria).
- **Zinco:** 27 su 116 non hanno completato (23%). Il punteggio medio all'ingresso era 22–25 su 100 senza soglia minima, e il successo era un miglioramento di 20 punti: pochi potevano raggiungerlo (ipotesi mia). I partecipanti erano scelti per età, non per carenza di zinco misurata.
- **Sulodexide, l'unico trial farmacologico positivo:** l'abstract dice che le osservazioni sono state raccolte dalle cartelle cliniche, il che mal si accorda con un trial prospettico in cieco (marcato `OTHER`); la scheda è stata registrata ad aprile 2016 con inizio dichiarato ad agosto 2014; un solo centro; nessuna entità dell'effetto nell'abstract.
- **Vestipitant:** nessun beneficio, e volume e disagio peggiori con il farmaco che con placebo sul periodo di trattamento. Il registro indica un solo esito primario (volume a 2 ore dalla dose); l'abstract elenca più misure senza indicarne una primaria.
- **Brexanolone:** solo sicurezza, 10 partecipanti su 20 previsti, senza controllo. Il paper dice che lo sponsor non intende sviluppare il farmaco per l'acufene: è il secondo `programme_status` registrato.
- **Ossitocina:** nessun dato raccolto. La scheda riporta 32 partecipanti con ossitocina e 1 con placebo, cosa che non corrisponde a un trial randomizzato a gruppi paralleli.
- **Ketamina:** studio di meccanismo. La soluzione salina è sempre venuta prima della ketamina, senza cieco; la scheda riporta p = 0,05 senza dire a quale confronto si riferisce.
- **Tossina botulinica e gomma alla nicotina:** nessun risultato ancora; compilati solo i fatti di disegno.
- **Registrazione a trial concluso o avviato:** 4 degli 11 trial (vardenafil, i due sul gabapentin, sulodexide). Per questi un endpoint "uguale al registro" dice poco.
- **Tempo dall'esordio:** 10 degli 11 trial ammettono acufene cronico (oltre 12 mesi); sul totale sono 18 su 32.
- **Totali sui 32 trial.** Confronto con il registro: 42 endpoint su 48 confrontati (31 uguali, 5 con definizione diversa, 6 con ruolo diverso); 6 non confrontati (4 perché l'abstract non indica un esito primario, 2 perché non c'è risultato). Minacce alla validità più frequenti: campione piccolo in 10 trial, esito registrato riportato diversamente in 9, nessun controllo inerte in 8, un solo centro in 8, nessun cieco in 7, abbandoni elevati in 6. Se il cieco abbia tenuto non è noto per 20 trial su 32.
- **Limiti dello schema v0.3 emersi** (candidati per la versione successiva): `primary_outcome` non ha un valore per "nessun risultato ancora" (il campo è omesso); `target_engagement_status` non ha un valore per "misurato, verdetto non dichiarato" (ketamina, registrata come `NOT_REPORTED`); `registry_match` non dice se la registrazione precede il trial; tra le cause dichiarate manca "popolazione o stadio della malattia sbagliati" (vardenafil, registrata come `OTHER`).

### Prima sintesi tra programmi (bozza)

Scritta il 2026-12-22, in inglese perché è destinata a ricercatori: [reports/v1_synthesis_draft.md](reports/v1_synthesis_draft.md). I conteggi sono in [data/processed/programme_synthesis.json](data/processed/programme_synthesis.json), calcolati dai record da [scripts/summarise_programme_records.py](scripts/summarise_programme_records.py); un test controlla che conteggi e tabella dei trial corrispondano ai record. **Bozza assistita da LLM, non rivista da un esperto: da non far circolare prima della revisione.**

- **Nessun risultato positivo replicato da un gruppo indipendente.** Su 23 trial con un esito di efficacia: 14 non raggiunto, 4 misto, 2 incerto, 3 raggiunto.
- **Pubblicazione:** per 5 dei 14 trial negativi non si trova un paper con il risultato di efficacia (ricerca PubMed ripetuta il 2026-12-22; TACTT2 ha un paper, ma solo sulla sicurezza); contengono 2.356 dei 3.682 arruolati nei trial negativi (64%). Tutti i 9 trial con esito raggiunto, misto o incerto hanno un paper.
- **Tempo dall'esordio:** gli 8 trial che escludono l'acufene cronico sono tutti negativi, ma appartengono a tre programmi che bloccano il recettore NMDA: tempo e meccanismo non si separano.
- **Correzione a un record:** in `sulodexide.json` il confronto sull'unico esito primario registrato è ora marcato come confermativo, come negli altri trial.

### Verifica sui testi completi e pubblicazione

Fatta il 2026-12-22, sui sei paper su cui poggiano i risultati principali.

- **Letti:** neramexane fase II, QUIET-1, TENT-A3, secondo trial Michigan. Nessun verdetto è cambiato.
  - Neramexane fase II: ha completato il 74,6% dei trattati, quindi si aggiunge `HIGH_ATTRITION`.
  - QUIET-1: differenza corretta 1,56 punti a favore del placebo, p = 0,678 nel paper e 0,9842 su EU CTR (le due fonti non concordano). Analisi per protocollo prevista e poi sostituita: si aggiunge `ANALYSIS_CHANGED_AFTER_START`. Risultati anche su EU CTR (2014-002179-27).
  - TENT-A3: il paper dice che l'endpoint primario non è raggiunto nella coorte intera. Il p = 0,022 del sottogruppo viene da un test a una coda contro la stima puntuale della prima fase.
  - Michigan: valori confermati.
- **Non letti:** sulodexide e gabapentin (Washington University). Sono a pagamento e non è stata trovata una copia aperta.
- **Fase III negative (neramexane 3001, 3002, 3003; TACTT2, TACTT3):** ricerca ripetuta su PubMed, Europe PMC, OpenAlex, Crossref e Consensus. Nessun paper con i risultati di efficacia. Alcune review dicono che AM-101 ha fallito la fase III.
- **Lavori precedenti:** il report ora cita ciò che era già noto (van Beurden 2021 sul reporting selettivo, McFerran 2019 sul target engagement, linea guida tedesca 2022) e presenta il progetto come risorsa strutturata, non come scoperta. Il fallimento di neramexane e AM-101 è noto; manca il paper con i risultati di efficacia.
- **Licenze:** MIT per il codice, CC BY-NC 4.0 per record e testi. I dati WHO ICTRP e le sinossi Merz mantengono i loro termini ([DATA_LICENSE.md](DATA_LICENSE.md)).
- **Pagina pubblica:** [docs/index.html](docs/index.html); il grafico è scritto da [scripts/build_page.py](scripts/build_page.py).

---

## 3. Roadmap operativa v1

- [x] Revisione iniziale del README e posizionamento del progetto
- [x] Mappatura delle fonti dati aperte vs chiuse
- [x] Allineamento sulla strategia v1 (domanda guida, `Programme > Trial`, 3 livelli epistemici, tagli scope)
- [x] **Fase 1a — Catalogo 796 trial (ClinicalTrials.gov + WHO ICTRP) + cross-link + Schema v0.1**
- [ ] **Fase 1b — Popolamento *vertical slice* (26 trial `DRUG` Fase 2/3 raggruppati per `Programme` + verifica fuzzy dark trials + principali programmi `DEVICE` neuromodulazione)**
- [ ] **Fase 2 — Output analitico v1** (bozza del 2026-12-22 in [reports/v1_synthesis_draft.md](reports/v1_synthesis_draft.md), da far rivedere): report sintetico sui pattern emersi (dark trials verificati, risposta placebo vs sham, finestra temporale, mismatch preclinico→clinico) da condividere con ricercatori (Tinnitus Quest / TRI / UNITI)

---

## 4. Prossimi passi immediati

0. **Rieseguire `scripts/crosslink_literature.py` quando Europe PMC risponde**, poi `scripts/build_phase1a_catalog.py`.
1. **Completare i programmi** (i 26 trial `DRUG` Fase 2/3 sono raggruppati in 15 programmi, vedi sezione 2): decidere se assegnare i 13 trial dello stesso farmaco fuori dai 26; cercare lo stato dei programmi nei comunicati degli sponsor. Estendere la verifica a mano ai 2 trial `UNKNOWN` e ai 35 trial di fase 2/3 degli altri registri, e decidere quali entrano nella *vertical slice*.
2. **Leggere i testi completi dei paper letti solo dall'abstract** (11 trial farmacologici e 2 di dispositivi; per primi sulodexide e gabapentin, a pagamento), per `preclinical_rationale`, tenuta del cieco, abbandoni e centri. I 17 programmi dell'elenco sono tutti compilati con lo schema v0.3 (2026-12-21).
3. **Raccogliere revisioni esterne** dei record, a partire dalle tre proposte nella pagina pubblica.
