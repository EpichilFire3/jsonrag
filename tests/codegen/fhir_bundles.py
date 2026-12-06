"""Small synthetic FHIR R4 Bundles, shared by the derive tests on the FHIR R4 metaschema and the tests of the shipped
FHIRR4Retriever. Nothing here is real data: every name, id and address is made up, and each resource holds the few fields
the HL7 FHIR R4 JSON schema requires of it and the ones a test reads.

CLINIC holds seven entries, each with a `fullUrl` of its own:

- 0, a Patient `p1`, and 1, a Practitioner with the same id `p1`, so a reference `Patient/p1` names one unit only when
  its type is read;
- 2, an Encounter `e1` whose subject is `Patient/p1`;
- 3, an Observation `o1` whose subject is `Patient/p1`, whose encounter is `Encounter/e1` and whose one performer, in a
  list, is `Practitioner/p1`; it holds a dateTime, an instant, and the Patient has a date;
- 4, an Observation whose subject `Patient/p9` names no Patient of the Bundle;
- 5, an Observation whose subject is the Patient's `fullUrl`, a `urn:uuid:` reference;
- 6, an Observation whose subject is an absolute URL ending in `Patient/p1`.

The FHIR R4 metaschema is not in the repository: it is read from this machine's metaschema directory, as the download
command left it.
"""

PATIENT_URL = "urn:uuid:0d8f3a52-7c4e-4b61-9a2d-5e1f6c3b8a90"
PRACTITIONER_URL = "urn:uuid:6b2e9f14-3a7d-4c58-b1e0-8f4d2a6c9e37"
ENCOUNTER_URL = "urn:uuid:9c4a7e21-5d3b-4f86-a0e2-1b7d3c5f8e46"
OBSERVATION_URL = "urn:uuid:2e7b5c93-8f1a-4d64-b3c0-7a9e1d4f6b28"
MISSING_SUBJECT_URL = "urn:uuid:4f1d8b36-2c9e-4a75-8e03-6d2b9f7a1c54"
URN_SUBJECT_URL = "urn:uuid:7a3e6f15-9b2d-4c87-a1f4-3e8c5b2d9a61"
ABSOLUTE_SUBJECT_URL = "urn:uuid:5b9c2d48-1e7f-4a36-9d05-8c4f1a6e3b72"
ABSOLUTE_PATIENT = "http://records.example/fhir/Patient/p1"

PATIENT = "/entry/0/resource"
PRACTITIONER = "/entry/1/resource"
ENCOUNTER = "/entry/2/resource"
OBSERVATION = "/entry/3/resource"
MISSING_SUBJECT = "/entry/4/resource"
URN_SUBJECT = "/entry/5/resource"
ABSOLUTE_SUBJECT = "/entry/6/resource"


def entry(full_url, resource):
    return {"fullUrl": full_url, "resource": resource}


def observation(identifier, subject, **keys):
    """An Observation with the fields FHIR R4 requires (status and code) and a subject reference."""
    return {
        "resourceType": "Observation",
        "id": identifier,
        "status": "final",
        "code": {"text": "Heart rate"},
        "subject": {"reference": subject},
        **keys,
    }


def bundle(*entries):
    return {"resourceType": "Bundle", "id": "clinic", "type": "collection", "entry": list(entries)}


CLINIC = bundle(
    entry(PATIENT_URL, {"resourceType": "Patient", "id": "p1", "gender": "female", "birthDate": "1970-03-14"}),
    entry(PRACTITIONER_URL, {"resourceType": "Practitioner", "id": "p1", "name": [{"family": "Okafor"}]}),
    entry(
        ENCOUNTER_URL,
        {
            "resourceType": "Encounter",
            "id": "e1",
            "status": "finished",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB"},
            "subject": {"reference": "Patient/p1"},
        },
    ),
    entry(
        OBSERVATION_URL,
        observation(
            "o1",
            "Patient/p1",
            encounter={"reference": "Encounter/e1"},
            performer=[{"reference": "Practitioner/p1"}],
            effectiveDateTime="2020-05-01T08:30:00Z",
            issued="2020-05-01T08:35:00.000Z",
        ),
    ),
    entry(MISSING_SUBJECT_URL, observation("o2", "Patient/p9")),
    entry(URN_SUBJECT_URL, observation("o3", PATIENT_URL)),
    entry(ABSOLUTE_SUBJECT_URL, observation("o4", ABSOLUTE_PATIENT)),
)

NO_BREAK_SPACE_POINTER = "/entry/0/resource/code/text"
# One Observation whose code text holds a no-break space (U+00A0), which the pattern of FHIR's string refuses.
NO_BREAK_SPACE = bundle(
    entry(
        OBSERVATION_URL,
        {
            "resourceType": "Observation",
            "id": "o1",
            "status": "final",
            "code": {"text": "Mitral stenosis"},
        },
    ),
)
# The pattern of FHIR R4's string definition, as the HL7 FHIR R4 JSON schema states it.
STRING_PATTERN = r"^[ \r\n\t\S]+$"


def read_id(retriever_class):
    """The $id of a class's metaschema (id before draft 6), an empty fragment left off."""
    metaschema = retriever_class.metaschema
    return metaschema.get("$id", metaschema.get("id")).rstrip("#")
