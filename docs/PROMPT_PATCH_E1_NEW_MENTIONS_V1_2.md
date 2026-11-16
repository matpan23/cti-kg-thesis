# Patch obbligatoria per il prompt E1 â€” new_mention_proposals

Quando trovi una mention valida non presente nei candidati GLiNER, aggiungila a
`new_mention_proposals` usando ESATTAMENTE questa struttura:

```json
{
  "proposal_local_id": "N001",
  "start_char": 123,
  "end_char_exclusive": 130,
  "surface": "Example",
  "notes": ""
}
```

Regole:
- gli ID devono essere sequenziali nell'ordine della lista: `N001`, `N002`, `N003`, ...;
- `start_char` e `end_char_exclusive` sono offset ASSOLUTI nel report;
- `surface` deve essere esattamente `text[start_char:end_char_exclusive]`;
- `notes` deve essere una stringa, anche vuota;
- non aggiungere altri campi;
- non aggiungere tipi semantici;
- non proporre uno span giÃ  presente tra i candidati GLiNER;
- non proporre due volte lo stesso span.

Se non ci sono mention mancanti:
`"new_mention_proposals": []`
