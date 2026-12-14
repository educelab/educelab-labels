# EduceLab Labels

Identifiers for the samples in an imaging project, and the labels that carry them.

## Identifiers

**Project**:
The imaging project a sample belongs to, named by a short string without spaces.

**Sample Index**:
A sample's number within its project, written zero-padded to a fixed width. The padding is part of the index.
_Avoid_: Sample number, row

**Sample ID**:
The human-readable identifier of a sample, in inverse domain style: `edu.uky.educelab.[project].[sample index]`.
_Avoid_: Readable ID, label ID

**Sample UUID**:
A sample's v5 UUID, derived from the parts of its Sample ID. It never changes once printed.
_Avoid_: Label UUID

**Sample List**:
The samples of one project, one per row, with each sample's index, ID, UUID and label content. It is the hand-off from generating IDs to printing labels.
_Avoid_: UUID CSV, ID file

## Labels

**Label**:
A printed tag that identifies one sample.
_Avoid_: Sticker, tag

**Label Design**:
What a label shows and how it is arranged, for one kind of label. A kind of label can gain new designs over time.
_Avoid_: Template, layout

**Label Sheet**:
A letter-size page of labels, printed on an ordinary printer and cut apart as stickers.
_Avoid_: Sheet label, page

**Tape Label**:
A label printed on tape by a tape label printer. Its content may differ from a Label Sheet's.
_Avoid_: Strip label, P-touch label

**Label Height**:
How far a Tape Label reaches across the tape. It is set by what the printer can print on, so it can be less than the tape's width (on a PT-1950, 18 mm tape gives 15.8 mm).
_Avoid_: Tape width (a different measure), label width

**Sample Card**:
A 5"×0.85" card that carries a sample's label and fits the slot in a Sample Square.
_Avoid_: Card stock, label card

**Sample Square**:
A marker set at a corner of a sample during imaging, with a slot for the sample's Sample Card.
_Avoid_: Holder, tray

**Batch**:
The labels sent to a printer in one go, printed in order with one cut option. Same meaning as in educelab-devices.
_Avoid_: Job, print run
