# Fix Point — Initial Presentation Plan


**Demo preparation:** Start the app and database, confirm the sample services are available, and prepare one customer ticket before presenting. Keep the customer and staff views ready to switch between, and avoid spending presentation time on setup or troubleshooting.

| Time | Part | What you will show |
| --- | ---: | --- |
|1min| Problem | **Setting:** Cellphone repair shop; **Personas:** Winston(Technician), needs to manage the queue while repairing phones. Rey(Customer), he wants to check the queue before spending time and money traveling from Iligan. **Problem:** A cellphone repair shop in Cagayan de Oro struggles to manage long weekday queues. Rey, who travels from Iligan, wants to check the queue before spending time and money on travel. Meanwhile, Winston, the technician, needs an easier way to manage waiting customers while repairing phones. **MVP:** customers can join the queue, track or leave their place, and staff can manage waiting tickets and record outcomes| 
|2min|User flow|Run the db, and app, demonstrate Joining the queue on a phone-width screen, see My place, then call and serve as staff|
|1min| Data | ERD: [ERD](../week4/erd.png), show the row and reports page in live demo.|
|2min|API|Run postman collections, results are in [collections](./screenshots/api-collections-test/) , send one request that must fail, just get sample from [api](../api.md)|
|1min|Code|/queue/<int:ticket_id>,this renders the html page for my place or the ticket/queue information of the customer, it also queries the database,  It retrieves a customer's ticket, calculates their queue information, and displays everything on the ticket page.|






