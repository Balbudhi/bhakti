# Reporting a security or privacy problem

Use [GitHub’s private reporting form](https://github.com/Balbudhi/bhakti/security/advisories/new).
Include the affected URL or commit, what you expected and what you observed.
Remove credentials, session data, listener details, signed links and private
source material. A synthetic example is enough. Keep these reports out of
public issues and pull requests.

## Before publishing

* Before the first push, inspect the author and committer with `git var GIT_AUTHOR_IDENT`
  and `git var GIT_COMMITTER_IDENT`. Set a project alias and a non-personal
  email locally if needed. Git stores both identities and the timestamp on
  each commit. Profile privacy settings cannot hide this information in a
  public repository.
* Record reproducible symptoms and platform requirements. Omit personal
  device details, unrelated projects, account balances and workspace paths.
* Git history, archived readers, workflow logs and release assets can all outlive
  a page. Keep raw evidence outside Git. Identify a source by edition, stable
  reference and digest where required.
* Review the staged paths and the actual patch. The privacy check scans tracked
  files and assembled output for local paths, recording files, common credential
  formats and private workspace exports. It reports locations without printing
  matches. It cannot identify every personal detail or credential.
* Run the public checks without account credentials. Only trusted deployments
  need publication credentials. The optional IndexNow key is served publicly
  for site verification. Keep its configuration in Actions secrets.
* If a credential is published, revoke or rotate it immediately. Check the live
  site, artifacts, logs and reachable Git references separately. Removing the
  file in a new commit leaves earlier copies available. Coordinate any history
  repair with maintainers before changing shared references.
