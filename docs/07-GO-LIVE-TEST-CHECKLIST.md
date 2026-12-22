# Go-Live Test Checklist

## Server
- [ ] Permanent folder is `C:\ITTicketing`.
- [ ] Fixed IP reserved.
- [ ] Docker starts after reboot.
- [ ] `/health` shows current version and LLM ready.
- [ ] Backup taken and restore tested.

## Staff flow
- [ ] Staff page opens from phone and another PC.
- [ ] Picture tile opens form.
- [ ] Smart Fill returns first-person wording through LLM.
- [ ] Offline fallback still submits if Ollama is stopped.
- [ ] Ticket code is issued.
- [ ] Tracking and reply work with ticket code plus contact.
- [ ] Attachment upload works.

## IT flow
- [ ] Admin password changed.
- [ ] Agent accounts created.
- [ ] Claim, assign, status, public comment and internal note tested.
- [ ] SLA warnings and saved views checked.
- [ ] Knowledge article and poster checked.

## Rollout
- [ ] Poster printed.
- [ ] Staff link bookmarked.
- [ ] Staff announcement sent with server link.
- [ ] One test ticket from each location.
- [ ] Support owner and escalation path named.
