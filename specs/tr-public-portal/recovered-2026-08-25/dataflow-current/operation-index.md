# Current ONESOURCE DataFlow operation index

Generated from the exact credential-free public OpenAPI captured in this directory.
Missing vendor operation IDs are reported as `absent`; none are synthesized.

| Method | Path | operationId | Summary |
|---|---|---|---|
| `GET` | `/clients` | `GetAppClients` | List clients |
| `GET` | `/codes` | `GetAppCodes` | List Codes |
| `GET` | `/dataproviders` | `GetAppDataProviders` | List Users |
| `GET` | `/dataproviders/groups` | `GetAppDataProvidersGroups` | List Groups |
| `GET` | `/entities` | `GetAppEntities` | List Entities |
| `GET` | `/jurisdictions` | `GetAppJurisdictions` | List Juridictions |
| `GET` | `/periods` | `GetAppPeriods` | List Periods |
| `POST` | `/platform/requests` | `CreateDataCollectionRequest` | Create a Request (Platform) |
| `PATCH` | `/platform/requests/dcrange/bulk` | `SetDcRange` | Sets the values of a range in a list of DataFlow requests |
| `PATCH` | `/platform/requests/dcranges/bulk` | `SetDcRanges` | Sets the values of multiple ranges for a single DataFlow request |
| `POST` | `/platform/requests/query` | `absent` | Retrieves a list of metadata Requests that match filtering parameters sent in the body |
| `POST` | `/platform/requests/query/data` | `absent` | Returns data of the selected Request |
| `POST` | `/platform/requests/query/dcrange` | `GetDcRange` | Gets the ranges of a DataFlow request |
| `POST` | `/platform/requests/query/table` | `GetTable` | Gets the Table Values for a DataFlow request |
| `POST` | `/platform/requests/query/values` | `GetValues` | Gets the cell values of a DataFlow request |
| `PATCH` | `/platform/requests/table/bulk` | `SetTable` | Sets the values of a table in a list of DataFlow requests |
| `PATCH` | `/platform/requests/values/bulk` | `SetValues` | Sets the values in a list of DataFlow requests |
| `GET` | `/platform/requests/{id}` | `GetDataCollectionRequestMetadata` | Get Request data, loader, or web Request by Id |
| `PATCH` | `/platform/requests/{id}` | `UpdateRequestProperties` | Update Request identifiers (Platform) |
| `POST` | `/platform/requests/{id}/checkout` | `PostCheckin` | Check a Request in or out (Platform) |
| `POST` | `/platform/requests/{id}/recalculate/{templateId}` | `CreateDataCollectionRequestRecalculate` | Recalculate Request formulas (Platform) |
| `GET` | `/platform/requests/{id}/snapshot` | `GetPlatformSnapshots` | List Request snapshots (Platform) |
| `POST` | `/platform/requests/{id}/snapshot` | `CreatePlatformSnapshot` | Create a Request snapshot (Platform) |
| `GET` | `/platform/requests/{id}/snapshot/{fileName}` | `GetPlatformSnapshot` | Get a specific Request snapshot  |
| `GET` | `/platform/templates` | `GetDataCollectionTemplate` | Returns the list of all templates |
| `POST` | `/platform/templates` | `GetDataCollectionPostTemplate` | Uploads a Template file |
| `GET` | `/platform/templates/{id}` | `GetDataCollectionTemplateMetadata` | Get Template metadata |
| `PUT` | `/platform/templates/{id}` | `UpdateTemplate` | Replace a Template's Excel file |
| `GET` | `/platform/templates/{id}/template` | `GetDataCollectionTemplateFile` | Returns the template excel file |
| `GET` | `/requests` | `GetRequests` | List DataFlow Requests |
| `POST` | `/requests` | `CreateRequest` | Create a Request |
| `DELETE` | `/requests/{id}` | `DeleteRequest` | Delete a Request |
| `GET` | `/requests/{id}` | `GetRequestDetails` | Get Request details, loader, or web Request by Id |
| `PATCH` | `/requests/{id}` | `PatchRequest` | Update Request properties |
| `PATCH` | `/requests/{id}/checkout` | `CheckInCheckOutRequest` | Check out/Check in a Request |
| `GET` | `/requests/{id}/history` | `GetHistory` | Request history |
| `POST` | `/requests/{id}/recalculate` | `PostApplicationRecalculate` | Recalculate Request |
| `POST` | `/requests/{id}/rollforward` | `RollForwardDto` | Roll forward a Request |
| `GET` | `/requests/{id}/snapshot` | `GetSnapshots` | Get the latest Request Snapshot |
| `POST` | `/requests/{id}/snapshot` | `CreateSnapShot` | Trigger snapshot creation for a Request |
| `GET` | `/requests/{id}/snapshot/{fileId}` | `GetSnapshot` | Gets Snapshot by fileId |
| `GET` | `/statustemplates` | `GetStatusTemplate` | List Status Templates |
| `POST` | `/statustemplates` | `CreateStatusTemplate` | Create a Status Template |
| `DELETE` | `/statustemplates/{id}` | `DeleteStatusTemplate` | Delete a Status Template |
| `GET` | `/statustemplates/{id}` | `GetStatusTemplateById` | Get Status Template details |
| `PATCH` | `/statustemplates/{id}` | `PatchStatusTemplate` | Updates a Status Template. |
| `POST` | `/statustemplates/{id}/status` | `CreateStatusTemplateStatus` | Add a status to a Status Template |
| `DELETE` | `/statustemplates/{id}/status/{statusId}` | `DeleteStatusTemplateStatus` | Delete a status from a Status Template |
| `PATCH` | `/statustemplates/{id}/status/{statusId}` | `UpdateStatusTemplateStatus` | Update a status within a Status Template |
| `GET` | `/templates` | `GetTemplates` | List DataFlow Templates |
| `GET` | `/templates/{id}` | `GetTemplateDetails` | DataFlow Template details |
| `GET` | `/templates/{id}/download` | `absent` | Download the Template Excel file |
| `GET` | `/years` | `GetAppYears` | List available years |

Catalogue slug: `api-onesource-dataflow-onesource-dataflow-apis`
Retrieved: `2026-08-25T06:37:04.851186Z`
