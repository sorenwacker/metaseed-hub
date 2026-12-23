# FAQ

Answers to questions users have asked about working with the hub. For connecting an agent, see the [MCP FAQ](mcp-faq.md).

## SEEK

**How do I get a new model of mine into SEEK?** A model reaches SEEK in three parts: ISA Templates for the sample tables, Extended Metadata Types for the fields of a Study or Assay, and the records a push creates. Only a SEEK administrator can install the first two.

1. In the [Spec Builder](spec-builder/index.md), give each entity its SEEK mapping (the *SEEK mapping* section of the entity). An entity that names an installed template writes the model version into the template title, for example `CropXR source (3.0.0)`: SEEK finds a template by its title alone, so titles without a version collide once a second version of the model is installed ([Template titles carry the version](datasets/seek.md)).
2. Publish the specification.
3. On the [SEEK page](datasets/seek.md), click **ISA templates** for a dataset of the model and pass the file to your SEEK administrator, who installs it. **Check SEEK** then shows whether every template is installed.
4. The Study and Assay types (Extended Metadata Types) must be installed on SEEK under the titles the specification names. The hub does not build their files yet; an administrator creates them in SEEK.
5. **Push to SEEK** creates the dataset's records in the chosen project.

**Can I push only some fields, for example the ones I just added to my model?** No. A push sends every record of the dataset with all its fields. A record that already exists on SEEK under the same title (Investigation, Study, Assay or sample) is reused as it is, not updated, so a field added to an existing record does not reach SEEK by pushing again. Adding fields to a model means a new model version, its templates and types installed on SEEK, and a push of the dataset on that version. A sample is reused only when its values equal the row being pushed; a row whose title matches a sample with other values is not uploaded, and the push result names the differing fields.

## Explorer

**How does the Explorer decide which entities and fields of two specifications are the same?** By name. Entities are matched by their name and fields by their name within the matched entity, ignoring upper and lower case. Ontology terms are not used for matching; a different ontology term on a matched entity or field shows as a difference. A matched field is compared on all its settings (type, required, allowed values and other constraints, description, ontology term); a difference in type, required or the type of items it holds is shown as a conflict, any other difference as modified. An entity named differently in the two specifications appears twice, once as removed and once as added.

## Spec Builder

**How can I add entities or fields from another specification to my draft?** The Spec Builder cannot do this yet ([#355](https://github.com/sorenwacker/metaseed-hub/issues/355)). What exists: start a new draft from a template, fork a whole published specification ([Viewing and forking published specifications](spec-builder/publishing.md)), or export both specifications as YAML, copy the entities or fields in a text editor, and import the result as a new draft ([Importing and exporting YAML](spec-builder/publishing.md)).

**How do I restrict the values a field accepts, such as a range, a fixed list or a pattern?** In the Spec Builder, open the field and fill in its **Constraints**: *Pattern* (a regular expression the value must match), *Min Length* and *Max Length* for text, *Minimum* and *Maximum* for numbers, *Min Items* and *Max Items* for lists, and *Allowed Values* for a fixed list. Over MCP, `spec_add_field` and `spec_update_field` take the same constraints as parameters. With the [metaseed command line](https://sorenwacker.github.io/metaseed/api/cli/), pass them as one JSON object in `--set constraints=...`, since `--set` reads a value as JSON where it can:

```
metaseed spec add-field draft.yaml Plot ph --type float --set 'constraints={"minimum":0,"maximum":14}'
metaseed spec add-field draft.yaml Plot setting --set 'constraints={"enum":["field","greenhouse"]}'
metaseed spec add-field draft.yaml Plot plot_id --set 'constraints={"pattern":"^P[0-9]{3}$"}'
```

`metaseed spec update-field` with `--set constraints=...` replaces all of a field's constraints with the object given, so name every constraint the field keeps. Run `metaseed spec validate` on the draft afterwards. A dataset on the specification is checked against the constraints when it is validated. Adding or tightening a constraint on a published specification is a breaking change and needs a MAJOR version ([Publishing was refused because my change is breaking](mcp-faq.md#building-specifications)).

## Datasets

**Why do I get a text box where I expect a list of allowed values?** Only a field with *Allowed Values* (under *Constraints* in the Spec Builder) is restricted to a list, and only such a field is a dropdown in the entity form and in the dataset table. *Suggested Values* are offered as you type in a text box, and any other value is accepted, since validation does not check them. A field with neither setting is a free-text field by design.
