# What is this?

<a id="what-is-this"></a>

This document explains how to use the generic REST API of this application: how
to filter, search, sort, and page results, and how to change the generic
behavior with callbacks.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Endpoints](#endpoints)
    * [Making a request](#making-a-request)
    * [Query parameters](#query-parameters)
      * [Filtering with where](#filtering-with-where)
      * [Searching with search](#searching-with-search)
      * [Sorting with order](#sorting-with-order)
      * [Paging with limit and offset](#paging-with-limit-and-offset)
      * [Selecting response fields with populate](#selecting-response-fields-with-populate)
    * [Error responses](#error-responses)
    * [Callbacks](#callbacks)
      * [Controller callback](#controller-callback)
      * [Resource lifecycle callbacks](#resource-lifecycle-callbacks)
        * [Default sorting](#default-sorting)
        * [Limits of a resource](#limits-of-a-resource)
        * [Changing data before it is saved](#changing-data-before-it-is-saved)
        * [Preventing an operation](#preventing-an-operation)
      * [Query builder callbacks and joins](#query-builder-callbacks-and-joins)
        * [The 1+N query problem](#the-1n-query-problem)
        * [Choosing between a left and an inner join](#choosing-between-a-left-and-an-inner-join)
        * [Loading relations in the same query](#loading-relations-in-the-same-query)
        * [Loading relations from the controller](#loading-relations-from-the-controller)
        * [Filtering by a relation](#filtering-by-a-relation)
        * [Passing arguments to a callback](#passing-arguments-to-a-callback)
      * [Checking queries in the Symfony profiler](#checking-queries-in-the-symfony-profiler)

## Endpoints [ᐞ](#table-of-contents)

<a id="endpoints"></a>

Controllers that extend `App\Rest\Controller` get their endpoints from the
action traits in `src/Rest/Traits/Actions/`. Each controller selects its own
traits, so a resource may offer only some of these endpoints:

| Request | Purpose | Query parameters |
| --- | --- | --- |
| `GET /v1/user` | List entities | All |
| `GET /v1/user/count` | Count entities | `where`, `search` |
| `GET /v1/user/ids` | List entity ids | `where`, `search` |
| `GET /v1/user/{id}` | Get one entity | `populate*` |
| `POST /v1/user` | Create an entity | `populate*` |
| `PUT /v1/user/{id}` | Update an entity | `populate*` |
| `PATCH /v1/user/{id}` | Update the given fields | `populate*` |
| `DELETE /v1/user_group/{id}` | Delete an entity | `populate*` |

`populate*` means `populate`, `populateAll`, and `populateOnly`.

## Making a request [ᐞ](#table-of-contents)

<a id="making-a-request"></a>

The examples use the development server and a JWT in the `TOKEN` environment
variable. Get a token with `POST /v1/auth/get_token`, or use an API key as
described in [authentication](CONCEPTS_AND_FEATURES.md#authentication). The user
list requires `ROLE_ADMIN`.

Let `curl` encode the parameters. JSON and `%` characters must be URL-encoded:

```bash
curl --insecure --get 'https://localhost:8000/v1/user' \
  --header "Authorization: Bearer $TOKEN" \
  --data-urlencode 'where={"username":["john","john-root"]}' \
  --data-urlencode 'order=-username' \
  --data-urlencode 'limit=10'
```

The same request in JavaScript:

```js
const parameters = new URLSearchParams({
  where: JSON.stringify({ username: ['john', 'john-root'] }),
  order: '-username',
  limit: '10',
});

const response = await fetch(`https://localhost:8000/v1/user?${parameters}`, {
  headers: { Authorization: `Bearer ${token}` },
});
```

The remaining examples show decoded values for readability.

## Query parameters [ᐞ](#table-of-contents)

<a id="query-parameters"></a>

You can combine all parameters in one request. `where` and `search` are joined
with `AND`.

### Filtering with where [ᐞ](#table-of-contents)

<a id="filtering-with-where"></a>

`where` is a JSON object. A simple filter maps a field name to a value:

| Example | Meaning |
| --- | --- |
| `{"username":"john"}` | Username equals `john` |
| `{"username":["john","john-root"]}` | Username is one of the values |
| `{"username":"john","lastName":"Doe"}` | Both conditions match |

Use `and` and `or` groups for other comparisons. Each comparison has exactly
three values: field, operator, and operand.

```json
{
  "and": [
    ["entity.username", "like", "john-%"],
    ["entity.username", "neq", "john-root"]
  ]
}
```

Groups can be combined with simple filters. This finds users whose last name is
`Doe` and who match at least one of the `or` comparisons:

```json
{
  "lastName": "Doe",
  "or": [
    ["entity.username", "eq", "john"],
    ["entity.email", "like", "%root%"]
  ]
}
```

These operators are available:

| Operator | Example |
| --- | --- |
| `eq`, `neq` | `["entity.username","neq","john"]` |
| `lt`, `lte`, `gt`, `gte` | `["entity.createdAt","gte","2026-01-01"]` |
| `in`, `notIn` | `["entity.username","notIn",["john","john-root"]]` |
| `like`, `notLike` | `["entity.email","like","%@test.com"]` |
| `between` | `["entity.createdAt","between",["2026-01-01","2026-12-31"]]` |
| `isNull`, `isNotNull` | `["entity.createdBy","isNull",null]` |

Remember these rules:

* `entity` is the alias of the requested entity. Simple filters add it
  automatically. Comparisons inside groups must include it.
* A simple filter with a `null` value, such as `{"username":null}`, is ignored.
  Use `isNull` instead.
* Fields of a related entity need a join. See [filtering by a relation](#filtering-by-a-relation).
* Any mapped field of the entity can be used in a filter, including fields that
  are not in the response. Consider this when you choose who can use the
  endpoint.

See [parameter handling](CONCEPTS_AND_FEATURES.md#parameter-handling) for the exact
validation and type conversion rules.

### Searching with search [ᐞ](#table-of-contents)

<a id="searching-with-search"></a>

`search` looks for text in the fields listed in the `$searchColumns` property of
the repository. For users these are `username`, `firstName`, `lastName`, and
`email`. A repository without search columns ignores the parameter.

| Example | Meaning |
| --- | --- |
| `admin root` | Any term matches any column |
| `{"or":["admin","root"]}` | Same as above |
| `{"and":["doe","admin"]}` | Every term matches at least one column |
| `{"and":["doe"],"or":["admin","root"]}` | Both groups match |

Use the JSON format when a term contains a space. For example, search user
groups with `{"or":["Root users"]}`. The whole term must be in one column.

To make fields searchable, list them in the repository:

```php
protected static array $searchColumns = ['username', 'email'];
```

A search column must be a field, not a relation. To search a field of a related
entity, use `alias.field` and add the join in the repository. See
`src/Repository/UserGroupRepository.php` for an example.

### Sorting with order [ᐞ](#table-of-contents)

<a id="sorting-with-order"></a>

| Example | Meaning |
| --- | --- |
| `order=username` | Ascending |
| `order=-username` | Descending |
| `order[lastName]=ASC&order[username]=DESC` | Several fields |

A comma-separated list, such as `order=lastName,-username`, is not supported.

### Paging with limit and offset [ᐞ](#table-of-contents)

<a id="paging-with-limit-and-offset"></a>

`limit` sets the maximum number of results and `offset` the number of results to
skip. This returns the second page of two users:

```text
?order=username&limit=2&offset=2
```

Always use `order` with paging. Without it the database can return rows in any
order, so the same row can appear on two pages. `limit=0` returns an empty list.

Each resource has a default limit, which is used when the request does not have
`limit`, and a maximum limit. Both are 1000 by default, and can be changed in
the resource class. See [limits of a resource](#limits-of-a-resource). A `limit`
over the maximum returns a `400` response.

The headers of the list response tell which limits were used, and how many items
there are in total:

| Header | Value |
| --- | --- |
| `X-Total-Count` | Number of all items that match `where` and `search` |
| `X-Limit` | Limit that was used |
| `X-Max-Limit` | Maximum limit of the resource |
| `X-Offset` | Offset that was used |

There are more items to fetch when `X-Offset` plus the number of returned items
is less than `X-Total-Count`. Use `/count` to get only the total:

```json
{"count":6}
```

`/ids` does not support paging. It always returns the ids of all matching items.

### Selecting response fields with populate [ᐞ](#table-of-contents)

<a id="selecting-response-fields-with-populate"></a>

Serializer groups on the entity decide which fields are in the response. The
entity name, such as `User`, is the base group.

| Example | Response contains |
| --- | --- |
| No parameter | Base fields |
| `populate=User.userGroups` | Base fields and user groups |
| `populate[]=User.userGroups&populate[]=UserGroup.name` | Both groups |
| `populateAll` | Base fields and all relations |
| `populateOnly&populate=User.username` | Only the username |

`User.userGroups` adds the relation with only the group ids. Adding
`UserGroup.name` also includes the names:

```json
{
  "id": "20000000-0000-1000-8000-000000000006",
  "username": "john-root",
  "userGroups": [
    {
      "id": "10000000-0000-1000-8000-000000000005",
      "name": "Root users"
    }
  ]
}
```

The example omits the other base fields. Find the available groups in the
`#[Groups]` attributes of the entity. An unknown group is ignored. A nested
value, such as `populate[][]=User`, returns HTTP 400. Write requests check this
after saving, so the change is stored even when the response is HTTP 400.

Populating relations can cause extra queries for each entity in the list. See
[the 1+N query problem](#the-1n-query-problem).

## Error responses [ᐞ](#table-of-contents)

<a id="error-responses"></a>

Invalid JSON, an unknown field, or an unknown operator returns HTTP 400:

```json
{
  "message": "Current 'where' parameter is not valid JSON.",
  "code": 400,
  "status": 400
}
```

Use `status` or the HTTP status code to detect errors. The value of `code`
depends on the source of the error. The development environment also adds a
`debug` field.

## Callbacks [ᐞ](#table-of-contents)

<a id="callbacks"></a>

Callbacks let you change the generic behavior without writing a new endpoint:

| Callback | Location | Use it to |
| --- | --- | --- |
| `processCriteria` | Controller | Change the query based on the HTTP request |
| `before*`, `after*` | Resource | Apply rules to every caller of the resource |
| `addCallback`, `add*Join` | Repository | Change the next query |

The PHP examples omit `use` statements. Add them for the classes you use.

### Controller callback [ᐞ](#table-of-contents)

<a id="controller-callback"></a>

`processCriteria` runs after `where` has been parsed. It runs for the list,
`/count`, and `/ids` endpoints. The list runs it twice: first like `/count` to
get the total, and then for the list itself.

This example adds support for `?domain=test.com`. Add it to the controller class
in `src/Controller/v1/User/UserController.php`:

```php
#[Override]
public function processCriteria(array &$criteria, Request $request, string $method): void
{
    $domain = $request->query->getString('domain');

    if ($domain !== '') {
        $criteria['and'][] = ['entity.email', 'like', '%@' . $domain];
    }
}
```

Adding to `$criteria['and']` keeps the filters that the client sent.

This callback does not run for `GET /v1/user/{id}` or for write requests. Do not
use it as the only access control. Use a security voter or a check that also
covers those requests.

### Resource lifecycle callbacks [ᐞ](#table-of-contents)

<a id="resource-lifecycle-callbacks"></a>

Each resource method has a `before` and an `after` callback:

| Method | Before | After |
| --- | --- | --- |
| `find` | `beforeFind` | `afterFind` |
| `findOne` | `beforeFindOne` | `afterFindOne` |
| `findOneBy` | `beforeFindOneBy` | `afterFindOneBy` |
| `count` | `beforeCount` | `afterCount` |
| `getIds` | `beforeIds` | `afterIds` |
| `create` | `beforeCreate` | `afterCreate` |
| `update` | `beforeUpdate` | `afterUpdate` |
| `patch` | `beforePatch` | `afterPatch` |
| `delete` | `beforeDelete` | `afterDelete` |
| `save` | `beforeSave` | `afterSave` |

Copy the signature from the matching trait in `src/Rest/Traits/`. Parameters
with `&` are passed by reference, so assigning to them changes the operation.

`create`, `update`, and `patch` run in this order:

1. `beforeCreate`, `beforeUpdate`, or `beforePatch`
2. DTO validation
3. DTO values are copied to the entity
4. `beforeSave`
5. Entity validation
6. The entity is saved
7. `afterSave`
8. `afterCreate`, `afterUpdate`, or `afterPatch`

Changes to an entity in an `after` callback can be saved by a later flush in the
same request. Do not change entities there only to change the response.

#### Default sorting [ᐞ](#table-of-contents)

<a id="default-sorting"></a>

Add this method to the class in `src/Resource/UserResource.php`:

```php
#[Override]
public function beforeFind(
    array &$criteria,
    array &$orderBy,
    ?int &$limit,
    ?int &$offset,
    array &$search,
): void {
    if ($orderBy === []) {
        $orderBy = [
            'username' => 'ASC',
        ];
    }
}
```

This also sorts the results of `find()` calls from PHP code.

#### Limits of a resource [ᐞ](#table-of-contents)

<a id="limits-of-a-resource"></a>

Override one or both of these properties in the resource class, for example in
`src/Resource/UserResource.php`:

```php
class UserResource extends RestResource
{
    #[Override]
    protected int $defaultLimit = 50;

    #[Override]
    protected int $maxLimit = 100;

    // ...
}
```

The default limit is never over the maximum limit, so it is enough to change only
`$maxLimit` when it is made smaller.

These limits are only for list requests of the REST API. Calls from PHP code are
not limited. For example, `UserResource::getUsersForGroup()` calls `find()` and
expects all users.

Do not change `$limit` in `beforeFind`, because the response headers would then
have a wrong limit. If `beforeFind` changes `$criteria` or `$search`, make the
same change in `beforeCount`, so that `X-Total-Count` matches the list.

#### Changing data before it is saved [ᐞ](#table-of-contents)

<a id="changing-data-before-it-is-saved"></a>

`beforeSave` covers create, update, and patch. Add this method to the class in
`src/Resource/UserResource.php`:

```php
#[Override]
public function beforeSave(EntityInterface $entity): void
{
    if ($entity instanceof User) {
        $entity->setEmail(mb_strtolower($entity->getEmail()));
    }
}
```

#### Preventing an operation [ᐞ](#table-of-contents)

<a id="preventing-an-operation"></a>

Throw an exception in a `before` callback to stop the operation. This returns
HTTP 409 when a user group still has users. Add this method to the class in
`src/Resource/UserGroupResource.php`:

```php
#[Override]
public function beforeDelete(string &$id, EntityInterface $entity): void
{
    if ($entity instanceof UserGroup && !$entity->getUsers()->isEmpty()) {
        throw new HttpException(Response::HTTP_CONFLICT, 'Group still has users.');
    }
}
```

### Query builder callbacks and joins [ᐞ](#table-of-contents)

<a id="query-builder-callbacks-and-joins"></a>

Repository joins and callbacks apply only to the next query that uses them, so
add them in a `before` callback. They apply to `find`, `findOne`, `count`, and
`getIds`. They do not apply to `findOneBy`.

A list request runs `count` for the total before it runs `find`. Add every join
that is used for filtering, every inner join, and every restriction to both
`beforeFind` and `beforeCount`. Otherwise the total is wrong, or the whole list
request fails. Only `addSelect` must be left out of `beforeCount`.

For `findOne`, use only joins and `addSelect`. Conditions that a callback adds
with `where` or `andWhere` are replaced by the id condition, so they do not
restrict the result. Use a security voter to restrict access to one entity.

#### The 1+N query problem [ᐞ](#table-of-contents)

<a id="the-1n-query-problem"></a>

The `1+N` query problem, also called `N+1` or `1-n`, is one of the most common
performance problems with ORMs such as Doctrine. Avoiding it is the main reason
to use these callbacks.

The problem occurs when a response contains related entities:

* `1` query loads the list of entities.
* `N` more queries load the related entities, at least one for each entity in the
  list.

Doctrine does this because it loads relations lazily by default. It runs a
separate query when the serializer reads a relation. The code works and the
response is correct, so the problem is easy to miss with a small development
database. A list of 100 users with their groups needs at least 101 queries.

For example, this request returns users with their groups and roles:

```text
?populate[]=User.userGroups&populate[]=UserGroup.role&populate[]=Role.description
```

Without joins, Doctrine runs queries like these (simplified):

```sql
SELECT * FROM user;
SELECT * FROM user_group WHERE user_id = 1;
SELECT * FROM role WHERE role = 'ROLE_ADMIN';
SELECT * FROM user_group WHERE user_id = 2;
SELECT * FROM role WHERE role = 'ROLE_ROOT';
-- and so on for each user
```

With a join and a select, one query loads all the users with their relations. The
response is the same. These are the query counts of the list request for the six
users in the test data. Each count contains one query for the total count, and one
for the ids of the page:

| Repository customization | Queries |
| --- | --- |
| None | 14 |
| `addLeftJoin` only | 14 |
| `addLeftJoin` and `addSelect` | 3 |

The number of queries grows with the number of users in the first two cases. It
stays the same in the last one.

Both parts are needed:

* The join makes the related table available to the query. You can then filter
  and sort by it, but Doctrine does not load the related entities.
* `addSelect` adds the related entities to the result, so Doctrine does not need
  to load them later.

Use the [Symfony profiler](#checking-queries-in-the-symfony-profiler) to confirm
the result.

#### Choosing between a left and an inner join [ᐞ](#table-of-contents)

<a id="choosing-between-a-left-and-an-inner-join"></a>

The join type decides what happens to entities that do not have the relation:

| Method | Entities without the relation | Use it when |
| --- | --- | --- |
| `addInnerJoin` | Removed from the result | The relation always exists |
| `addLeftJoin` | Kept in the result | The relation can be missing or empty |

For example, a user group always has a role. An inner join is correct, because it
does not remove any groups. A left join returns the same groups, but it tells the
reader that the role is optional, which is not true:

```php
$this->getRepository()->addInnerJoin(['entity.role', 'role']);
```

A user does not always belong to a group. An inner join would remove the users
without groups from the response, so a left join is needed:

```php
$this->getRepository()
    ->addLeftJoin(['entity.userGroups', 'userGroups'])
    ->addLeftJoin(['userGroups.role', 'role']);
```

The second join is also a left join, although each group has a role. A user
without groups has no group row to join a role to, so an inner join would remove
that user. The repository also adds all inner joins before the left joins. An
`addInnerJoin` that uses an alias from `addLeftJoin` therefore causes a query
error.

Use an inner join for a missing relation only when you want to remove those
entities. This also changes the results of `/count` and `/ids` when you add the
join there.

#### Loading relations in the same query [ᐞ](#table-of-contents)

<a id="loading-relations-in-the-same-query"></a>

Add the joins and the select in `src/Resource/UserResource.php`. Use `beforeFind`
for lists and `beforeFindOne` for a single entity:

```php
class UserResource extends RestResource
{
    #[Override]
    public function beforeFind(
        array &$criteria,
        array &$orderBy,
        ?int &$limit,
        ?int &$offset,
        array &$search,
    ): void {
        $this->loadGroupsAndRoles();
    }

    #[Override]
    public function beforeFindOne(string &$id): void
    {
        $this->loadGroupsAndRoles();
    }

    private function loadGroupsAndRoles(): void
    {
        $this->getRepository()
            ->addLeftJoin(['entity.userGroups', 'userGroups'])
            ->addLeftJoin(['userGroups.role', 'role'])
            ->addCallback(static function (QueryBuilder $queryBuilder): void {
                $queryBuilder->addSelect('userGroups', 'role');
            });
    }
}
```

Each join has two values: the relation and an alias for it. The next join and
`addSelect` use that alias.

Remember these rules:

* Use `addLeftJoin` when the relation can be missing or empty. See
  [choosing between a left and an inner join](#choosing-between-a-left-and-an-inner-join).
* Load only the relations that clients usually populate. The query loads them
  even when the response does not contain them. To load them only when needed, see
  [loading relations from the controller](#loading-relations-from-the-controller).
* Avoid selecting several unrelated collections in one query. The database
  returns every combination of their rows.
* Do not use `addSelect` in `beforeCount` or `beforeIds`, because those queries
  select only a count or ids.

#### Loading relations from the controller [ᐞ](#table-of-contents)

<a id="loading-relations-from-the-controller"></a>

The resource example above loads the relations for every caller, also when the
response does not contain them. A controller knows the request, so it can add the
joins only when the client asks for a specific serialization group.

This example uses the custom group `Set.UserWithGroups`. A group that starts with
`Set.` replaces the base fields, so the response contains only the fields that
have this group.

The example changes these files:

| File | Change |
| --- | --- |
| `src/Entity/User.php` | Define the group, add it to `$id` and `$username` |
| `src/Entity/Traits/UserRelations.php` | Add the group to `$userGroups` |
| `src/Entity/UserGroup.php` | Add the group to `$id`, `$name`, and `$role` |
| `src/Entity/Role.php` | Add the group to `$id` |
| `src/Resource/UserResource.php` | Add a method that prepares the query |
| `src/Controller/v1/User/UserController.php` | Call the method when needed |

In the code below, `// ...` means existing code that you keep as it is.

**Step 1: define the group in `src/Entity/User.php`.** Add the constant next to
the other `SET_*` constants, and add the group to the `#[Groups]` attribute of
`$id` and `$username`:

```php
class User implements EntityInterface, UserInterface, UserGroupAwareInterface
{
    // ...

    final public const string SET_USER_WITH_GROUPS = 'Set.UserWithGroups';

    // ...

    #[Groups([
        'User',
        'User.username',

        // ...

        self::SET_USER_WITH_GROUPS,
    ])]
    private string $username = '';

    // ...
}
```

**Step 2: add the group to the related fields.** The `$userGroups` property of the
user is in the trait `src/Entity/Traits/UserRelations.php`:

```php
trait UserRelations
{
    // ...

    #[Groups([
        'User.userGroups',

        User::SET_USER_WITH_GROUPS,
    ])]
    protected Collection|ArrayCollection $userGroups;

    // ...
}
```

Add `User::SET_USER_WITH_GROUPS` in the same way to the existing `#[Groups]`
attributes of `$id`, `$name`, and `$role` in `src/Entity/UserGroup.php`, and of
`$id` in `src/Entity/Role.php`. In `Role`, `$id` is a constructor parameter.

**Step 3: prepare the query in `src/Resource/UserResource.php`.** Add this method
to the class, and import `Doctrine\ORM\QueryBuilder`:

```php
class UserResource extends RestResource
{
    // ...

    public function loadGroupsAndRoles(): void
    {
        $this->getRepository()
            ->addLeftJoin(['entity.userGroups', 'userGroups'])
            ->addLeftJoin(['userGroups.role', 'role'])
            ->addCallback(static function (QueryBuilder $queryBuilder): void {
                $queryBuilder->addSelect('userGroups', 'role');
            });
    }
}
```

**Step 4: call the method in `src/Controller/v1/User/UserController.php`.** Add
`processCriteria` to the class, after the constructor. Import `App\Entity\User`
and `Symfony\Component\HttpFoundation\Request`. The generic list endpoint calls
the method automatically:

```php
class UserController extends Controller
{
    // ...

    #[Override]
    public function processCriteria(array &$criteria, Request $request, string $method): void
    {
        $populate = (array)($request->query->all()['populate'] ?? []);

        if (
            $this->isRestMethod($method, Controller::METHOD_FIND)
            && in_array(User::SET_USER_WITH_GROUPS, $populate, true)
        ) {
            $this->getResource()->loadGroupsAndRoles();
        }
    }
}
```

Clients can now request the group:

```text
?populate=Set.UserWithGroups
```

```json
[
  {
    "id": "20000000-0000-1000-8000-000000000006",
    "username": "john-root",
    "userGroups": [
      {
        "id": "10000000-0000-1000-8000-000000000005",
        "role": {
          "id": "ROLE_ROOT"
        },
        "name": "Root users"
      }
    ]
  }
]
```

The number of queries does not depend on the number of users. Requests without
the group are not changed.

Remember these rules:

* `processCriteria` also runs for `/count`, `/ids`, and the total count of the
  list. The `$method` check is needed because those queries must not use
  `addSelect`. `$method` contains the full method name, so check it with
  `isRestMethod` and `Controller::METHOD_FIND`, `Controller::METHOD_COUNT`, or
  `Controller::METHOD_IDS`.
* `processCriteria` does not run for `GET /v1/user/{id}`. Use `beforeFindOne` in
  the resource for that request.
* Use either this example or the resource example for the same relations, not
  both.

#### Filtering by a relation [ᐞ](#table-of-contents)

<a id="filtering-by-a-relation"></a>

Add the joins in `src/Resource/UserResource.php` for every operation that accepts
filters:

```php
class UserResource extends RestResource
{
    #[Override]
    public function beforeFind(
        array &$criteria,
        array &$orderBy,
        ?int &$limit,
        ?int &$offset,
        array &$search,
    ): void {
        $this->joinRoles();
    }

    #[Override]
    public function beforeCount(array &$criteria, array &$search): void
    {
        $this->joinRoles();
    }

    #[Override]
    public function beforeIds(array &$criteria, array &$search): void
    {
        $this->joinRoles();
    }

    private function joinRoles(): void
    {
        $this->getRepository()
            ->addLeftJoin(['entity.userGroups', 'userGroups'])
            ->addLeftJoin(['userGroups.role', 'role']);
    }
}
```

Clients can now use the join aliases in `where` and `order`:

```text
?where={"role.id":"ROLE_ROOT"}
```

Do not filter by an alias that is also in `addSelect`. Doctrine then loads only
the matching related entities, and the response omits the others. Add a second
join with its own alias for filtering:

```php
$this->getRepository()
    ->addLeftJoin(['entity.userGroups', 'filterGroups'])
    ->addLeftJoin(['filterGroups.role', 'filterRole']);
```

Clients then filter with `?where={"filterRole.id":"ROLE_ROOT"}`.

#### Passing arguments to a callback [ᐞ](#table-of-contents)

<a id="passing-arguments-to-a-callback"></a>

The second argument of `addCallback` contains values for the callback. Bind them
as parameters instead of adding them to the query string:

```php
$this->getRepository()->addCallback(
    static function (QueryBuilder $queryBuilder, string $domain): void {
        $queryBuilder
            ->andWhere('entity.email LIKE :emailDomain')
            ->setParameter('emailDomain', '%@' . $domain);
    },
    ['test.com'],
);
```

Use this in `beforeFind`, `beforeCount`, and `beforeIds`. Use named parameters,
as above, because the generic filters use numbered parameters.

### Checking queries in the Symfony profiler [ᐞ](#table-of-contents)

<a id="checking-queries-in-the-symfony-profiler"></a>

Always check the executed queries after you add or change a callback, join, or
select. A correct response does not prove that the queries are correct. For
example, the response is the same with 3 and 14 queries.

The profiler is available in the development environment. Each response has an
`X-Debug-Token` header that identifies its profile:

1. Make the request and show only the token header:

   ```bash
   curl --insecure --silent --get 'https://localhost:8000/v1/user' \
     --header "Authorization: Bearer $TOKEN" \
     --data-urlencode 'populate=User.userGroups' \
     --dump-header - --output /dev/null | grep -i '^x-debug-token:'
   ```

2. Open `https://localhost:8000/_profiler/TOKEN?panel=db` in a browser. Replace
   `TOKEN` with the value of the header. To see the most recent request, use
   <https://localhost:8000/_profiler/latest?panel=db> instead.

The `X-Debug-Token-Link` header contains a complete link, but it starts with
`http://`. Change it to `https://` when you use port 8000.

Check these things in the Doctrine panel:

| Check | What to look for |
| --- | --- |
| Number of queries | It does not grow when the response has more entities |
| Repeated queries | No query is repeated for each entity (`1+N`) |
| Joins | The query has the expected `LEFT JOIN` or `INNER JOIN` |
| Selected columns | `SELECT` contains columns of the related entities |
| Conditions | `WHERE` has your conditions with the correct parameters |
| Speed | `Explain query` shows how the database runs the query |

Use `Group similar statements` to find repeated queries. The `View runnable query`
link shows the query with its parameters, so you can run it in a database client.
The `View query backtrace` link shows the code that started the query.

The panel shows all queries of the request. This includes queries that are not
from your callback, such as loading the authenticated user. Compare the result
with and without your change, and repeat the request with a different `limit`, to
see what your callback does.

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
