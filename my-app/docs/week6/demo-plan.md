# Fix Point — Initial Presentation Plan


**Demo preparation:** Start the app and database, confirm the sample services are available, and prepare one customer ticket before presenting. Keep the customer and staff views ready to switch between, and avoid spending presentation time on setup or troubleshooting.

| Time | Part | What you will show |
| --- | ---: | --- |
|1min| Problem | **Setting:** Cellphone repair shop; **Personas:** Winston(Technician), needs to manage the queue while repairing phones. Rey(Customer), he wants to check the queue before spending time and money traveling from Iligan. **Problem:** A cellphone repair shop in Cagayan de Oro struggles to manage long weekday queues. Rey, who travels from Iligan, wants to check the queue before spending time and money on travel. Meanwhile, Winston, the technician, needs an easier way to manage waiting customers while repairing phones. **MVP:** customers can join the queue, track or leave their place, and staff can manage waiting tickets and record outcomes| 
|2min|User flow|Run the db, and app, demonstrate Joining the queue on a phone-width screen, see My place, then call and serve as staff|
|1min| Data | ERD: [ERD](../week4/erd.png), show the row and reports page in live demo.|
|2min|API|Run postman collections, results are in [collections](./screenshots/api-collections-test/) , send one request that must fail, just get sample from [api](../api.md)|
|1min|Code|/queue/<int:ticket_id>,this renders the html page for my place or the ticket/queue information of the customer, it also queries the database,  It retrieves a customer's ticket, calculates their queue information, and displays everything on the ticket page.|

## Failure plan

**Screenshots**
![s1](./screenshots/fail-plan1.png)
![s2](./screenshots/fail-plan2.png)
![s3](./screenshots/fail-plan3.png)
![s4](./screenshots/fail-plan4.png)
![s5](./screenshots/fail-plan5.png)
![s6](./screenshots/fail-plan6.png)


## Answers to expected questions

**Data — Why these tables and keys? What happens on delete?**

Customers, tickets, services, technicians, device photos, and `services_chosen` store separate facts and avoid repeating customer/service data. Each table has an ID primary key; foreign keys connect tickets to customers and technicians, and connect selected services/photos to tickets. A ticket can have multiple services through `services_chosen`. Deleting a ticket removes its selected-service links and photos. A service referenced by tickets cannot be deleted; deleting a referenced customer is restricted by the database foreign key, and deleting a technician sets ticket assignments to `NULL`.

**Queries — Walk me through this join. Where is your index used?**

The staff queue starts with tickets, joins each ticket to its customer, then left-joins its selected services and service names so tickets still appear even if no service is linked. `string_agg` combines multiple service names; `EXISTS` applies the service filter without duplicating tickets. The partial `ix_tickets_waiting_created_at_id` index supports finding and ordering waiting tickets by `created_at, id`; the service-filtered plan also uses `ix_services_chosen_service_ticket`. In the recorded test, the shared queue changed from a sequential scan and sort (21.893 ms) to an index-only scan (2.674 ms).

**Concurrency — What if two users do this at the same moment?**

If two staff members press **Call next** together, the first request locks the oldest waiting ticket. The other skips that locked row and can claim the next one. This uses `FOR UPDATE SKIP LOCKED`; if no waiting ticket is available, the operation returns no ticket.

**Validation — What stops bad data if someone skips your form?**

The server validates submissions independently of browser controls. It checks the customer name, phone or email, selected active service IDs, and uploaded image MIME types; the API validates its JSON or multipart input too. Database constraints provide another layer: required fields, valid ticket statuses, unique ticket codes/service names, positive service durations, and foreign keys that prevent invalid references.
