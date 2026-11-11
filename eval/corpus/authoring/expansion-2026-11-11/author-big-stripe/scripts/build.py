"""Write queries.jsonl, query_meta.jsonl, gold_equiv.jsonl and reasons.jsonl from the authored table.

Run with: python3 -I build.py
"""
import json
import os

BASE = "/home/sahil/projects/json-rag/.research/json-rag/query-growth"
BRIEFS = os.path.join(BASE, "draw/briefs/big_stripe.jsonl")
OUT = os.path.join(BASE, "author-big-stripe")
SPEC = "/home/sahil/projects/json-rag/eval/corpus/data/w-big/stripe_spec3.json"

# id suffix -> (query, persona or None)
Q = {
"001": ("Remove a VAT number that was attached to one of my customers by mistake. I have the customer ID and the ID of the tax ID object.", None),
"002": ("One of the co-owners of a shop we signed up just moved and got a new phone number. How do I fix her details on the shop's business profile?", "Operations lead at a marketplace that onboards independent shops; wants to correct a co-owner's contact details."),
"003": ("We stopped counting API calls for our old add-on a while back and switched that tracker off. The add-on is coming back, so can I turn the same tracker on again instead of making a new one?", "Billing engineer at a usage-priced SaaS relaunching an add-on whose usage tracking was retired."),
"004": ("The card machine on our counter is stuck waiting for a customer to tap, but they walked off. How do I make it stop asking from our back-office app?", "Cafe owner whose countertop card machine is driven from a back-office app."),
"005": ("Fetch the Terminal configuration objects on my account, optionally returning only the one marked as the account default.", None),
"006": ("Delete a bank account that was saved as a payment source on a customer, given the customer ID and the bank account ID.", None),
"007": ("I want to see what happens to a subscriber after three months of renewals without actually waiting three months. Can I set up a pretend calendar that starts on a date I pick?", "QA tester at a subscription box company checking renewal behaviour over several months."),
"008": ("Remove a person, such as a former director, from the legal entity of a Connect account so they are no longer listed on it.", None),
"009": ("A customer wants to know what their next bill would look like if they moved to the bigger plan today. Is there a way to show them the numbers before we change anything?", "Customer success rep at a SaaS answering an upgrade question."),
"010": ("Get the history of debits and credits recorded against a customer's billing credit grant, filtered to one credit grant ID.", None),
"011": ("We built our rent collection years ago, and our form hands back a one-time code for the tenant's bank account. How do I tie that code to the tenant's record so we can use the account again?", "Maintainer of an old rent-collection integration that still saves tenants' bank accounts from a form token."),
"012": ("Our tutors get money sent to their banks every day and the fees are eating them alive. Can we move one tutor to once a week and keep a small cushion of money in their account?", "Platform operator at a tutoring marketplace managing tutors' payout timing."),
"013": ("Deactivate an existing trial offer so it can no longer be applied to new subscriptions.", None),
"014": ("I want to see how much one particular client used our pay-per-use API over the last week, day by day. How do I narrow the usage totals down to just that client?", "Account manager at an AI API startup reviewing one client's usage."),
"015": ("Someone keeps pulling money out of our business account that the payments company holds for us. How can I see every pull that came in from outside, including the ones that failed?", "Finance person at a startup whose business account is held through its payments provider."),
"016": ("List the inbound transfers into a Treasury financial account, and separately confirm the microdeposit amounts a customer entered to verify their bank account on a SetupIntent.", None),
"017": ("In test mode, push an InboundTransfer that is still processing into the succeeded state so I can exercise my webhook handler.", None),
"018": ("Send funds from a Treasury financial account to the account holder's own external bank account, with a custom statement descriptor.", None),
"019": ("Simulate a failure for an outbound transfer in test mode once it has reached processing.", None),
"020": ("Which filter on the Issuing transactions list limits results to one specific card, and does it take the card's ID?", None),
"021": ("Marketing renamed one of the perks our paid plans unlock. How do I change its display name without breaking things for customers who already have it?", "Product manager at a SaaS whose plan perks are tracked in the payments system."),
"022": ("When I reject a connected account for fraud, does the returned account still carry the individual's person details, and which subset can my platform see?", None),
"023": ("We ordered some carbon removal yesterday and need to back out. Once I call it off, where in the reply do I see how many tonnes that order covered?", "Sustainability lead at an online shop who bought carbon removal and changed her mind."),
"024": ("We're launching an 'advanced exports' perk that only premium customers should get. How do I register that perk so I can hook it up to our plans later?", "Founder adding a new premium-only capability to a SaaS."),
"025": ("Given a PaymentIntent ID, find the tax association that shows which tax transactions Stripe attempted to create for that payment.", None),
"026": ("Add metadata, such as an internal ticket number, to an existing refund on a charge.", None),
"027": ("Submit the descriptor code from a microdeposit to finish verifying a customer's US bank account while paying with a PaymentIntent.", None),
"028": ("Fetch a single quote by its ID to check whether the customer has accepted it yet.", None),
"029": ("List the transfers I've sent to one connected account, filtered by transfer_group, newest first.", None),
"030": ("A customer filed a chargeback with their bank over a $12 order, and it's honestly not worth fighting. How do I just accept the loss and close it out?", "Owner of a small online candle shop facing a low-value chargeback."),
"031": ("Retrieve a Climate order by ID to check its delivery status, and add a beneficial owner as a new person on a connected account.", None),
"032": ("After I call off a driver's ID check that they never finished, does the one-time code we used to open the check screen still work, or should we throw it away?", "Developer at a car-rental app that verifies driver's licences before pickup."),
"033": ("I pulled up one of our invoice designs and can't remember if it's the real one or one I made while testing. What in its details tells me which it is?", "Freelance developer setting up branded invoice designs for a client."),
"034": ("List OutboundPayments sent from a given financial account to a specific customer, filtered by status.", None),
"035": ("When I restart a membership that was on hold, what does the trial part of the reply tell me, for example what happens if their card is missing when the trial ends?", "Developer at a fitness app that lets members put their membership on hold."),
"036": ("I don't have the physical card terminal yet. How can I fake a customer filling in the on-screen form so my code sees a finished answer?", "Developer building an on-device customer survey before the hardware arrives."),
"037": ("In my fuel-pump test, which ID goes in the web address when I lock in the final amount after the pump stops: the hold's ID or the card's?", "Developer at a fuel-card startup testing pump pre-authorisations."),
"038": ("A customer returned one of the two books they bought. How do I give back just the money for that one book to their card?", "Owner of an independent online bookstore handling a partial return."),
"039": ("Cancel a pending top-up before the funds land in my balance.", None),
"040": ("I shared a pay-here link for my workshop on Instagram. The workshop is full now, so how do I make the link show a 'sold out' note instead of taking money?", "Yoga studio owner selling workshop spots through a shared link."),
"041": ("Our accountant added our company's own VAT number to our account. How do I look it up to see whether it was checked and approved?", "Bookkeeper at a small agency checking the company's own tax number."),
"042": ("Two things: I need to see one specific adjustment we made to a customer's store credit last month, and separately the details of our 'priority support' perk.", "Support agent at a SaaS answering a billing question and a plan question."),
"043": ("On a Financial Connections account, which field gives the name of the bank or institution that holds it?", None),
"044": ("Get an invoice by ID so I can read its amount due and the hosted invoice page URL.", None),
"045": ("After I send our proof for a chargeback on an order, how can I tell from the answer whether I'm still able to just refund the customer instead?", "Owner of an online electronics shop fighting a chargeback."),
"046": ("I need to add a new co-owner to one of our sellers' business details, and also pull up the tax number we have on file for one of our buyers.", "Onboarding specialist at a B2B marketplace."),
"047": ("When I draw up a bill for a member, what's that extra bit of text that shows on their card statement, and where do I see it on the bill?", "Gym owner who bills members with one-off bills."),
"048": ("Create an instant payout from my available balance to my own bank account.", None),
"049": ("When I add a note to money we pulled back from a seller, what does the second ID in the web address refer to: the pullback itself or the original payment to them?", "Finance analyst at a marketplace annotating clawbacks from sellers."),
"050": ("After starting an input collection on a reader, which part of the returned reader object describes the action it is currently performing?", None),
"051": ("Update the evidence on an Issuing dispute I haven't submitted yet, for example to add the explanation the cardholder gave.", None),
"052": ("Report that a payment recorded outside Stripe was refunded, and look up an Apple Pay domain registration by its ID.", None),
"053": ("What is lookup_key on an active entitlement, and how long can it be?", None),
"054": ("We tagged all our holiday prices with a 'season: winter' label. How can I find every one of them without scrolling through the whole list?", "Operations manager at a gift shop with seasonal pricing."),
"055": ("Start collecting card details on a smart reader for a PaymentIntent, but don't confirm it yet, so I can inspect the card first.", None),
"056": ("A customer agreed to a discounted first year and then full price. Now they want the discount to last 18 months. How do I change the plan we already set up for their future billing?", "Billing admin at a B2B software company managing negotiated contracts."),
"057": ("Two things for our billing code: show me all the plans a given customer is currently paying for, and record that they just sent 500 emails so it counts toward their bill.", "Developer at a metered email-sending service."),
"058": ("I need to set a customer up so they pay a promo rate for three months and then the normal rate, and also start tracking gigabytes stored per customer so we can bill for it.", "Founder of a cloud storage startup setting up billing."),
"059": ("I have the code for one of our plan prices from an old order. How do I look up how much it charges and how often?", "Developer at a SaaS investigating an old order."),
"060": ("List the jurisdictions where I'm registered to collect tax, only the registrations that are currently active.", None),
"061": ("How much money is sitting in my account right now that I could send to my bank, and how much is still on its way in?", "Owner of a small handmade jewellery shop checking her funds."),
"062": ("Detach an entitlement feature from a product so customers who buy that product stop getting it.", None),
"063": ("Retrieve one transfer to a connected account by its ID to check how much of it has been reversed so far.", None),
"064": ("Retrieve a specific PaymentMethod belonging to a given customer, using both the customer ID and the payment method ID.", None),
"065": ("Switch an existing subscription from the classic billing mode to flexible.", None),
"066": ("Get the country spec for Japan to see which currencies and payment methods connected accounts there support.", None),
"067": ("A customer moved and the billing address on their saved card is out of date, so the zip code check keeps failing. How do I fix the address on the card we already have?", "Support agent at a meal-kit subscription company."),
"068": ("Retrieve one transaction from a customer's cash balance, such as a bank transfer that was applied to it.", None),
"069": ("A chargeback came in and the amount looks odd. How do I tell which money it's counted in, like dollars or euros?", "Owner of an online shop that sells to customers in several countries."),
"070": ("We're testing our register without real cards. How do I pretend a shopper tapped their card on the in-store device, tip included?", "Developer building a point-of-sale app for a coffee chain."),
"071": ("We have a few versions of the page where customers manage their own plan. How do I pull up the settings of one version to see whether cancelling is allowed there?", "Developer maintaining a SaaS self-service account page."),
"072": ("After marking a test card as shipped, what do the lifecycle_controls on the returned card mean, for example automatic cancellation rules?", None),
"073": ("Archive an invoice rendering template so no new customers or invoices can be assigned to it.", None),
"074": ("Look up a single Issuing transaction by ID to see the merchant and amount charged on my company card.", None),
"075": ("List the customer portal configurations that are active, and cancel a subscription immediately with a final invoice for any unbilled usage.", None),
"076": ("I handed out company cards to our sales team. How can I get a list of every card we've given out, say just the frozen ones or the one ending in 1234?", "Office manager responsible for company spending cards."),
"077": ("Attach a PaymentIntent that was paid separately to an open invoice so it counts toward the invoice's amount paid.", None),
"078": ("We add one-off charges to clients' next bill, like extra design hours. How can I see all the ones still waiting to be billed for one client?", "Bookkeeper at a design agency."),
"079": ("What does DELETE /v1/apple_pay/domains/{domain} do, and can I use it to drop an Apple Pay domain I registered for an old storefront?", None),
"080": ("What perks does our 'Pro' package currently come with? I want the full list for that one package.", "Product manager at a SaaS auditing what each package includes."),
"081": ("On a Treasury DebitReversal, which field points back to the ReceivedDebit that was reversed?", None),
"082": ("We gave back part of our commission on a booking last week. How do I pull up that one specific give-back to check the amount?", "Owner of a booking marketplace that takes a commission on each booking."),
"083": ("A customer asked us to delete their saved card from their account for good. How do I take it off so it can never be charged again?", "Support agent at an online subscription service handling a privacy request."),
"084": ("I want a list of only the sellers who signed up with us during March. How do I narrow it to that date range?", "Growth analyst at a marketplace of independent sellers."),
"085": ("We keep a few block lists of emails and card fingerprints for our fraud checks. How do I see all the lists we've set up?", "Fraud analyst at an online ticket seller."),
"086": ("In our test setup for company cards, how do I mark a pretend end-of-day batch from the card network as done, so I can check our reconciliation code?", "Developer testing reconciliation for a corporate card program."),
"087": ("List the owners of a linked bank account through Financial Connections, given the ownership ID.", None),
"088": ("List all disputes raised against a given PaymentIntent, and list the carbon removal orders I've placed.", None),
"089": ("Send an Issuing dispute to the card network now that all the required evidence is filled in.", None),
"090": ("Start a payment on a Terminal reader for a PaymentIntent and let the reader collect and process the card in one step.", None),
"091": ("We closed our downtown branch for good. How do I remove that store from the places our card machines are registered to?", "Owner of a small restaurant group closing one site."),
"092": ("Create a trial offer that charges a reduced price for two billing intervals and then moves the subscription item to the regular price.", None),
"093": ("I've been drafting a bill for a client and it's ready. How do I lock it in so I can send it myself, without it charging them on its own?", "Freelance consultant who bills clients by invoice."),
"094": ("Look up promotion codes by their customer-facing code string, returning only the active ones.", None),
"095": ("I asked for a monthly summary of the deposits sent to our bank to be generated. Where do I find the actual downloadable file once it's ready?", "Accountant at an e-commerce company reconciling payouts."),
"096": ("Page through the line items of a tax calculation before the calculation expires.", None),
"097": ("On a refund retrieved through its charge, what does balance_transaction tell me about the effect on my account balance?", None),
"098": ("A customer on our monthly plan wants to add an extra seat bundle to the same bill. How do I tack that on without touching what they already have?", "Billing admin at a team-chat SaaS."),
"099": ("We already have this customer's details and card on file. How do I sign them up for our monthly plan with a 14-day free trial?", "Developer at a meal-planning app starting paid plans."),
"100": ("For an audit, I need all the payment pages customers went through last month, plus the list of directors and owners recorded for one of our sellers.", "Compliance lead at a marketplace preparing an audit."),
}

# id suffix -> list parallel to gold_ops; each element: list of ([METHOD, path], reason)
E = {
"001": [[(["DELETE", "/v1/tax_ids/{id}"], "(b) alternative path: the top-level tax ID endpoint deletes 'an existing account or customer tax_id object', returns the same deleted_tax_id, and the query's customer tax ID is addressable by its ID alone.")]],
"002": [[(["POST", "/v1/accounts/{account}/people/{person}"], "(b) alias path: /people is the same Update a person operation as /persons, with identical parameters, body and response.")]],
"006": [[(["DELETE", "/v1/customers/{customer}/sources/{id}"], "(b) alternative path: same 'Delete a customer source' operation, identical description, parameters and payment_source response; the generic sources path covers bank accounts."),
         (["DELETE", "/v1/customers/{customer}/cards/{id}"], "(b) alternative path: the spec defines it identically ('Delete a specified source for a given customer', same parameters and payment_source response); the path name differs only.")]],
"008": [[(["DELETE", "/v1/accounts/{account}/people/{person}"], "(b) alias path: /people is the same Delete a person operation as /persons, identical definition.")]],
"011": [[(["POST", "/v1/customers/{customer}/sources"], "(b) alternative path: same create-source operation (identical description, body with bank_account/source token and payment_source response)."),
         (["POST", "/v1/customers/{customer}/cards"], "(b) alternative path: the spec defines it identically to the gold (same description, bank_account and source token body, payment_source response).")]],
"026": [[(["POST", "/v1/refunds/{refund}"], "(b) alternative path: same update-refund action on the same refund object, metadata-only body and refund response; the charge-scoped path only adds the charge ID.")]],
"030": [[(["POST", "/v1/charges/{charge}/dispute/close"], "(b) alternative path: closes the same dispute addressed by its charge; same action and dispute response. The query identifies the dispute by the order, not by an ID type.")]],
"031": [[], [(["POST", "/v1/accounts/{account}/people"], "(b) alias path: /people is the same Create a person operation as /persons, identical definition.")]],
"038": [[(["POST", "/v1/charges/{charge}/refunds"], "(b) alternative path: same create-refund action on a charge with amount for a partial refund; the gold is the legacy variant that returns the charge instead of the refund, a representation difference the query does not care about."),
         (["POST", "/v1/refunds"], "(b) alternative path: the top-level create refund takes the charge in the body and supports a partial amount; same action and resource as the legacy charge refund.")]],
"043": [[(["GET", "/v1/financial_connections/accounts/{account}"], "(b) alias path: linked_accounts is the older alias of financial_connections/accounts; identical description, parameters and financial_connections.account response, so institution_name is exposed in the same role.")]],
"045": [[(["POST", "/v1/disputes/{dispute}"], "(b) alternative path: the same submit-evidence update on the same dispute (evidence, submit, metadata), addressed by dispute ID instead of charge; returns the dispute with is_charge_refundable in the same role.")]],
"046": [[(["POST", "/v1/accounts/{account}/persons"], "(b) alias path: /persons is the same Create a person operation as /people, identical definition.")],
        [(["GET", "/v1/tax_ids/{id}"], "(b) alternative path: the top-level tax ID retrieve returns 'an account or customer tax_id object' with the same tax_id schema; the query's buyer tax number is reachable by ID.")]],
"057": [[(["GET", "/v1/subscriptions"], "(b) alternative path: lists the same subscriptions with the customer query parameter and by default excludes canceled ones; the API does the filtering, so no superset is returned.")], []],
"069": [[(["GET", "/v1/charges/{charge}/dispute"], "(b) alternative path: retrieves the same dispute addressed by its charge and returns the dispute schema, so currency is exposed in the same role.")]],
"075": [[], [(["DELETE", "/v1/customers/{customer}/subscriptions/{subscription_exposed_id}"], "(b) alternative path: same cancel-subscription action on the same subscription, also supports invoice_now for the final invoice; differs only by the customer segment in the path.")]],
"087": [[(["GET", "/v1/linked_accounts/{account}/owners"], "(b) alias path: linked_accounts is the older alias of financial_connections/accounts; identical List Account Owners definition with the required ownership parameter.")]],
"097": [[(["GET", "/v1/refunds/{refund}"], "(b) alternative path: retrieves the same refund by ID with the same refund schema, so balance_transaction is exposed in the same role.")]],
"099": [[(["POST", "/v1/subscriptions"], "(b) alternative path: same create-subscription action for an existing customer (customer in the body), with trial_period_days and the same subscription response.")]],
"100": [[], [(["GET", "/v1/accounts/{account}/people"], "(b) alias path: /people is the same List all persons operation as /persons, with the same relationship filter.")]],
}


def main():
    spec = json.load(open(SPEC))
    briefs = [json.loads(l) for l in open(BRIEFS)]
    qf = open(os.path.join(OUT, "queries.jsonl"), "w")
    mf = open(os.path.join(OUT, "query_meta.jsonl"), "w")
    ef = open(os.path.join(OUT, "gold_equiv.jsonl"), "w")
    rf = open(os.path.join(OUT, "reasons.jsonl"), "w")
    for b in briefs:
        k = b["id"][-3:]
        query, persona = Q[k]
        assert (persona is None) == (b["style"] == "llm"), k
        qf.write(json.dumps({"id": b["id"], "workload": b["workload"], "doc": b["doc"], "style": b["style"],
                             "query": query, "gold_ops": b["gold_ops"], "gold_pointer": b["gold_pointer"]},
                            ensure_ascii=False) + "\n")
        mf.write(json.dumps({"id": b["id"], "kind": b["kind"], "persona": persona,
                             "author": b["author"] or "claude"}, ensure_ascii=False) + "\n")
        eq = E.get(k, [[] for _ in b["gold_ops"]])
        assert len(eq) == len(b["gold_ops"]), k
        out = []
        for g, lst in zip(b["gold_ops"], eq):
            row = []
            for (m, p), reason in lst:
                assert m.lower() in spec["paths"][p], (k, m, p)
                assert [m, p] != g, k
                row.append([m, p])
                rf.write(json.dumps({"id": b["id"], "gold": g, "equiv": [m, p], "reason": reason},
                                    ensure_ascii=False) + "\n")
            out.append(row)
        ef.write(json.dumps({"id": b["id"], "equiv": out}) + "\n")
    for f in (qf, mf, ef, rf):
        f.close()


if __name__ == "__main__":
    main()
